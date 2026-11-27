# وَرَقَة — دليل التشغيل والنشر

## تشغيل محلي
pip install -r requirements.txt
ADMIN_PASSWORD="كلمة-قوية" WHATSAPP_NUMBER="9677XXXXXXXX" CURRENCY="ريال" python app.py
المتجر: http://localhost:5000  ·  الإدارة: http://localhost:5000/admin

## النشر على Render (الأسهل)
1. ارفع مجلد المشروع إلى GitHub.
2. Render ← New ← Blueprint ← اختر المستودع (يقرأ render.yaml).
3. أدخل ADMIN_PASSWORD و WHATSAPP_NUMBER عند الطلب.
4. بعد النشر: المتجر على رابط الخدمة، والإدارة على رابط-الخدمة/admin.
(القرص الدائم على Render خدمة مدفوعة؛ بدونه تضيع البيانات عند كل نشر.)

## أي VPS أو Railway
docker build -t waraqa . && docker run -d -p 80:8000 -v waraqa-data:/data -e ADMIN_PASSWORD=... -e WHATSAPP_NUMBER=... -e HTTPS=1 waraqa
على Railway: أضف Volume على المسار /data.

## متغيرات البيئة
ADMIN_PASSWORD (إلزامي، غيّره) · WHATSAPP_NUMBER بصيغة دولية بدون + · CURRENCY · DATA_DIR · HTTPS=1 عند استخدام https

## النسخ الاحتياطي
انسخ مجلد DATA_DIR بالكامل (waraqa.db + covers + files).
