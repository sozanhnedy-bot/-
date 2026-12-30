cmake_minimum_required(VERSION 3.22.1)
project(tinyasr_jni C)

# The Rust library is built per ABI by the workflow and dropped in libs/<abi>/libtinyasr.a.
add_library(tinyasr STATIC IMPORTED)
set_target_properties(tinyasr PROPERTIES
        IMPORTED_LOCATION ${CMAKE_CURRENT_SOURCE_DIR}/libs/${ANDROID_ABI}/libtinyasr.a)

add_library(tinyasr_jni SHARED tinyasr_jni.c)
target_link_libraries(tinyasr_jni tinyasr android log m dl)
