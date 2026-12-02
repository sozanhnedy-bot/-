# وكيل Meta السحابي — World News

أُضيف مشروع مستقل داخل cloudflare/meta-agent ليكون خدمة سحابية منفصلة عن APK.

## ما الذي يعمل في هذه النسخة؟
- استقبال المهمة وحفظها مؤقتًا في Cloudflare KV.
- تشغيل متصفح Chromium سحابي عبر Cloudflare Browser Run.
- فتح موقع Meta AI الرسمي فقط.
- فحص ظهور واجهة الاستخدام أو طلب تسجيل الدخول أو التحقق البشري.
- حفظ لقطة شاشة مؤقتة وإرجاع حالة المهمة إلى التطبيق.
- حماية نقاط الاتصال برمز Bearer محفوظ كـ Worker Secret.

## حدود النسخة الحالية
هذه بنية الوكيل السحابي الأولى، وليست أتمتة كاملة لتوليد الصور وإرجاعها. لا يتم إدخال كلمة مرور أو OTP، ولا تجاوز CAPTCHA أو حماية Meta، ولا ندّعي توليد صورة قبل استلامها فعلًا. جلسات Browser Run معرّفة كجلسات آلية وقد تمنعها Meta.

## الإعداد والنشر
1. إنشاء KV namespace باسم WORLD_NEWS_META_AGENT في Cloudflare.
2. وضع معرّفها في cloudflare/meta-agent/wrangler.jsonc.
3. من المجلد تشغيل npm install.
4. تعيين السر: npx wrangler secret put AGENT_API_TOKEN.
5. النشر: npm run deploy.

لم يتم النشر على حساب Cloudflare بعد؛ يلزم إعداد المورد والسر من صاحب الحساب. لا تضع أسرار Cloudflare أو Meta داخل GitHub أو APK.

## نقاط الاتصال
كل الطلبات تتطلب Authorization: Bearer <AGENT_API_TOKEN>.
- GET /health
- POST /v1/jobs لإنشاء مهمة تحتوي prompt
- POST /v1/jobs/{id}/inspect لفحص واجهة Meta AI
- GET /v1/jobs/{id} لقراءة الحالة
- GET /v1/jobs/{id}/screenshot لاستلام لقطة الشاشة

تنتهي المهمة بعد 24 ساعة واللقطة بعد 30 دقيقة. راجع حدود Browser Run المجانية قبل الاستخدام المتكرر؛ لن يتم تفعيل شحن أو استخدام مدفوع تلقائيًا.
