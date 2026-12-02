# World News — وكيل Meta السحابي (مرحلة وسيط المهام)

## ما تم بناؤه
هذا المجلد يحتوي وسيط مهام مستقلًا عن APK:
- يستقبل أمر توليد صورة من World News عبر `POST /v1/jobs`.
- يخزن المهمة في Cloudflare KV لمدة 7 أيام.
- يتيح للعامل المنفصل استلام مهمة واحدة عبر `POST /v1/runner/claim`.
- يتيح الاستعلام عن حالة المهمة عبر `GET /v1/jobs/{id}`.
- يتيح للعامل تسليم رابط النتيجة أو سبب الفشل عبر `PUT /v1/jobs/{id}/result`.
- حماية كل المسارات عدا health بترويسة Bearer secret.

## مهم جدًا — حدود التنفيذ
هذا **وسيط وطابور مهام فقط**، وليس وكيل متصفح مكتملًا. لا يوجد في هذا التغيير عامل متصفح متصل بحساب Meta، ولا يتم تسجيل الدخول أو توليد الصور فعليًا. يجب إضافة عامل متصفح منفصل بعد التأكد من سماح Meta بطريقة الاستخدام. لا يتجاوز تسجيل الدخول أو CAPTCHA أو أي حماية، ولا يخزن جلسة Meta أو كلمة مرورها.

## إعداد Cloudflare يدويًا (بدون تفعيل أي خدمة مدفوعة)
1. أنشئ KV Namespace باسم `WORLD_NEWS_AGENT_JOBS` من لوحة Cloudflare.
2. أنشئ Worker وارفع `worker.js`.
3. اربط KV binding باسم `AGENT_JOBS` مع الـ namespace أعلاه.
4. أضف Worker Secret باسم `AGENT_TOKEN`، وأنشئ قيمة عشوائية طويلة واحتفظ بها خارج GitHub وAPK.
5. استخدم خطة Cloudflare المجانية فقط، ولا تفعل Browser Rendering أو أي منتج عليه تكلفة دون مراجعة السعر والحدود أولًا.

## واجهات الخدمة
كل الطلبات تتطلب `Authorization: Bearer <AGENT_TOKEN>` باستثناء `GET /health`.

### إنشاء مهمة
```http
POST /v1/jobs
Content-Type: application/json
Authorization: Bearer <AGENT_TOKEN>

{"task":"generate_image","prompt":"Create a news image about ..."}
```

### استلام مهمة بواسطة runner
```http
POST /v1/runner/claim
Authorization: Bearer <AGENT_TOKEN>
```

### فحص الحالة
```http
GET /v1/jobs/{jobId}
Authorization: Bearer <AGENT_TOKEN>
```

### تسليم النتيجة
```http
PUT /v1/jobs/{jobId}/result
Authorization: Bearer <AGENT_TOKEN>
Content-Type: application/json

{"resultUrl":"https://..."}
```

أو عند الفشل:
```json
{"error":"Meta did not expose an accessible result"}
```

## التكلفة
الكود لا يستدعي Meta API ولا أي API مدفوع. استضافة Worker/KV تعتمد على حدود الخطة المجانية الحالية لحساب Cloudflare. لا توجد عملية نشر تلقائي أو إنشاء موارد Cloudflare من هذا المستودع؛ يلزم إعدادها من لوحة الحساب.
