#define _GNU_SOURCE
/* JNI bridge for tinyasr: on-device speech recognition with the Arabic pack.
 *
 * The model files are extracted from the APK's assets to the app's files directory by
 * TinyAsr.java, so they are loaded from disk (tinyasr_load_file) and never held in RAM twice.
 * Audio comes in as mono float PCM at 16 kHz, which is what the library requires.
 */
#include <jni.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sched.h>
#include <android/log.h>

#include "tinyasr.h"

#define TAG "TinyAsrJni"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, TAG, __VA_ARGS__)

static tinyasr_models *g_models = NULL;
static char g_last_error[512];

static void set_error(const char *message) {
    if (message == NULL) message = "";
    snprintf(g_last_error, sizeof g_last_error, "%s", message);
}

/* The big cores carry the parallel steps; mixing them with the little ones is slower, so pin first. */
static int pin_to_big_cores(void) {
    int cap[CPU_SETSIZE], n = 0, max = 0, big = 0;
    for (; n < CPU_SETSIZE; n++) {
        char path[64];
        snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/cpu_capacity", n);
        FILE *f = fopen(path, "r");
        if (f == NULL) break;
        if (fscanf(f, "%d", &cap[n]) != 1) cap[n] = 0;
        fclose(f);
        if (cap[n] > max) max = cap[n];
    }
    cpu_set_t set;
    CPU_ZERO(&set);
    for (int i = 0; i < n; i++) {
        if (max > 0 && cap[i] * 10 >= max * 9) {
            CPU_SET(i, &set);
            big++;
        }
    }
    if (big > 0 && sched_setaffinity(0, sizeof set, &set) != 0) {
        LOGI("could not pin to the big cores");
    }
    return big;
}

typedef struct {
    char *data;
    size_t len;
    size_t cap;
} textbuf;

static void tb_put(textbuf *tb, const char *s, size_t n) {
    if (tb->len + n + 1 > tb->cap) {
        size_t next = tb->cap ? tb->cap : 256;
        while (next < tb->len + n + 1) next *= 2;
        char *grown = realloc(tb->data, next);
        if (grown == NULL) return;
        tb->data = grown;
        tb->cap = next;
    }
    memcpy(tb->data + tb->len, s, n);
    tb->len += n;
    tb->data[tb->len] = 0;
}

static void tb_put_utf8(textbuf *tb, unsigned cp) {
    char out[4];
    size_t n;
    if (cp < 0x80) { out[0] = (char) cp; n = 1; }
    else if (cp < 0x800) { out[0] = (char) (0xC0 | (cp >> 6)); out[1] = (char) (0x80 | (cp & 0x3F)); n = 2; }
    else if (cp < 0x10000) {
        out[0] = (char) (0xE0 | (cp >> 12));
        out[1] = (char) (0x80 | ((cp >> 6) & 0x3F));
        out[2] = (char) (0x80 | (cp & 0x3F));
        n = 3;
    } else {
        out[0] = (char) (0xF0 | (cp >> 18));
        out[1] = (char) (0x80 | ((cp >> 12) & 0x3F));
        out[2] = (char) (0x80 | ((cp >> 6) & 0x3F));
        out[3] = (char) (0x80 | (cp & 0x3F));
        n = 4;
    }
    tb_put(tb, out, n);
}

static unsigned hex4(const char *p) {
    unsigned value = 0;
    for (int i = 0; i < 4; i++) {
        char c = p[i];
        value <<= 4;
        if (c >= '0' && c <= '9') value |= (unsigned) (c - '0');
        else if (c >= 'a' && c <= 'f') value |= (unsigned) (c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') value |= (unsigned) (c - 'A' + 10);
        else return 0xFFFD;
    }
    return value;
}

/* Every event the library returns is a JSON array; the words carry their text in "text":"...".
 * Collect those texts in order, one space between pieces, decoding the JSON escapes. */
static void collect_texts(const char *json, textbuf *tb) {
    if (json == NULL) return;
    const char *p = json;
    while ((p = strstr(p, "\"text\":\"")) != NULL) {
        p += 8;
        while (*p != 0 && *p != '"') {
            if (*p == '\\') {
                p++;
                char c = *p;
                if (c == 0) break;
                if (c == 'u') {
                    unsigned cp = hex4(p + 1);
                    p += 5;
                    if (cp >= 0xD800 && cp <= 0xDBFF && p[0] == '\\' && p[1] == 'u') {
                        unsigned low = hex4(p + 2);
                        if (low >= 0xDC00 && low <= 0xDFFF) {
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
                            p += 6;
                        }
                    }
                    tb_put_utf8(tb, cp);
                } else if (c == 'n' || c == 'r' || c == 't') {
                    tb_put(tb, " ", 1);
                    p++;
                } else {
                    tb_put(tb, &c, 1);
                    p++;
                }
            } else {
                tb_put(tb, p, 1);
                p++;
            }
        }
        tb_put(tb, " ", 1);
    }
    if (tb->len > 0 && tb->data[tb->len - 1] == ' ') {
        tb->data[--tb->len] = 0;
    }
}

JNIEXPORT jboolean JNICALL
Java_com_threadsdocumentarynews_app_TinyAsr_nativeLoad(JNIEnv *env, jclass clazz, jstring asr_path, jstring vad_path) {
    const char *asr = (*env)->GetStringUTFChars(env, asr_path, NULL);
    const char *vad = (*env)->GetStringUTFChars(env, vad_path, NULL);
    if (g_models != NULL) {
        tinyasr_free(g_models);
        g_models = NULL;
    }
    char err[512];
    err[0] = 0;
    g_models = tinyasr_load_file(asr, vad, err, sizeof err);
    (*env)->ReleaseStringUTFChars(env, asr_path, asr);
    (*env)->ReleaseStringUTFChars(env, vad_path, vad);
    if (g_models == NULL) {
        set_error(err);
        LOGE("load failed: %s", err);
        return JNI_FALSE;
    }
    int big = pin_to_big_cores();
    tinyasr_set_threads(g_models, big > 0 ? (uint32_t) big : 1);
    set_error("");
    LOGI("loaded tinyasr v%u, %u languages, first=%s, chunk=%ums, threads=%d",
         (unsigned) tinyasr_version(), (unsigned) tinyasr_lang_count(g_models),
         tinyasr_lang(g_models, 0) == NULL ? "?" : tinyasr_lang(g_models, 0),
         (unsigned) tinyasr_chunk_ms(g_models), big > 0 ? big : 1);
    return JNI_TRUE;
}

JNIEXPORT jint JNICALL
Java_com_threadsdocumentarynews_app_TinyAsr_nativeLangCount(JNIEnv *env, jclass clazz) {
    return g_models == NULL ? 0 : (jint) tinyasr_lang_count(g_models);
}

JNIEXPORT jstring JNICALL
Java_com_threadsdocumentarynews_app_TinyAsr_nativeLangAt(JNIEnv *env, jclass clazz, jint index) {
    const char *code = g_models == NULL ? NULL : tinyasr_lang(g_models, (uint32_t) index);
    return (*env)->NewStringUTF(env, code == NULL ? "" : code);
}

JNIEXPORT jstring JNICALL
Java_com_threadsdocumentarynews_app_TinyAsr_nativeLastError(JNIEnv *env, jclass clazz) {
    return (*env)->NewStringUTF(env, g_last_error);
}

/* The whole file, one pass: audio is pushed in two-second chunks and the finished pieces are drained. */
JNIEXPORT jstring JNICALL
Java_com_threadsdocumentarynews_app_TinyAsr_nativeTranscribe(JNIEnv *env, jclass clazz, jfloatArray pcm, jstring lang) {
    if (g_models == NULL) {
        set_error("the model is not loaded");
        return NULL;
    }
    const char *code = (*env)->GetStringUTFChars(env, lang, NULL);
    char err[512];
    err[0] = 0;
    tinyasr_file *file = tinyasr_file_new(g_models, code, 4, err, sizeof err);
    if (file == NULL) {
        set_error(err);
        LOGE("file_new failed for %s: %s", code, err);
        (*env)->ReleaseStringUTFChars(env, lang, code);
        return NULL;
    }
    jsize total = (*env)->GetArrayLength(env, pcm);
    jfloat *samples = (*env)->GetFloatArrayElements(env, pcm, NULL);
    textbuf tb = {NULL, 0, 0};
    const jsize step = 16000 * 2;
    for (jsize at = 0; at < total; at += step) {
        jsize n = (total - at) < step ? (total - at) : step;
        tinyasr_file_push(file, samples + at, (size_t) n);
        const char *event;
        while ((event = tinyasr_file_next(file)) != NULL) {
            collect_texts(event, &tb);
        }
    }
    tinyasr_file_finish(file);
    const char *event;
    while ((event = tinyasr_file_next(file)) != NULL) {
        collect_texts(event, &tb);
    }
    tinyasr_file_free(file);
    (*env)->ReleaseFloatArrayElements(env, pcm, samples, JNI_ABORT);
    (*env)->ReleaseStringUTFChars(env, lang, code);
    set_error("");
    jstring out = (*env)->NewStringUTF(env, tb.data == NULL ? "" : tb.data);
    free(tb.data);
    return out;
}

JNIEXPORT void JNICALL
Java_com_threadsdocumentarynews_app_TinyAsr_nativeRelease(JNIEnv *env, jclass clazz) {
    if (g_models != NULL) {
        tinyasr_free(g_models);
        g_models = NULL;
    }
}
