import os,io,json,sqlite3,time,secrets,hmac
from functools import wraps
from flask import Flask,request,jsonify,session,send_from_directory,g,abort
from PIL import Image,ImageOps
B=os.path.dirname(os.path.abspath(__file__))
D=os.environ.get('DATA_DIR',os.path.join(B,'data'))
COV=os.path.join(D,'covers');FIL=os.path.join(D,'files')
for p in(COV,FIL):os.makedirs(p,exist_ok=True)
PW=os.environ.get('ADMIN_PASSWORD','admin123')
WA=os.environ.get('WHATSAPP_NUMBER','967700000000')
CUR=os.environ.get('CURRENCY','ريال')
DB=os.path.join(D,'waraqa.db')
app=Flask(__name__,static_folder=None)
kf=os.path.join(D,'secret.key')
if not os.path.exists(kf):open(kf,'w').write(secrets.token_hex(32))
app.secret_key=open(kf).read()
app.config.update(MAX_CONTENT_LENGTH=300*2**20,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',SESSION_COOKIE_SECURE=os.environ.get('HTTPS','0')=='1',PERMANENT_SESSION_LIFETIME=60*60*12)
FAIL={}
@app.after_request
def sec(r):
    r.headers.update({'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'same-origin'})
    if request.path.startswith('/api/admin') or request.path=='/admin':r.headers['Cache-Control']='no-store'
    return r
@app.get('/healthz')
def hz():return 'ok'
SCH="""create table if not exists categories(id integer primary key autoincrement,name text unique);
create table if not exists books(id integer primary key autoincrement,title text,author text,description text,category_id integer,cover text,active integer default 1,rating real default 4.5,rating_count integer default 0,sales integer default 0,pdf_price integer,pdf_file text,audio_price integer,audio_file text,video_price integer,video_url text,video_file text,created_at integer);
create table if not exists orders(id integer primary key autoincrement,code text unique,customer text,items text,total integer,status text default 'جديد',paid integer default 0,delivered integer default 0,created_at integer);"""
def init():
    c=sqlite3.connect(DB);c.executescript(SCH)
    if not c.execute('select count(*) from categories').fetchone()[0]:
        c.executemany('insert into categories(name) values(?)',[(x,)for x in['أدب ورواية','تطوير الذات','دين وفكر','علوم وتقنية','تعليم']])
    c.commit();c.close()
init()
def db():
    if 'db' not in g:
        g.db=sqlite3.connect(DB);g.db.row_factory=sqlite3.Row
    return g.db
@app.teardown_appcontext
def cl(e):
    c=g.pop('db',None)
    if c:c.close()
def admin(f):
    @wraps(f)
    def w(*a,**k):
        if not session.get('admin'):return jsonify(error='غير مصرح'),401
        return f(*a,**k)
    return w
@app.errorhandler(400)
@app.errorhandler(404)
def err(e):return jsonify(error=getattr(e,'description','خطأ')),e.code
# ---------- images ----------
def compress(raw,mx=(600,900),target=150000):
    im=ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    if im.mode not in('RGB','RGBA'):im=im.convert('RGB')
    im.thumbnail(mx,Image.LANCZOS)
    q=88
    while True:
        b=io.BytesIO();im.save(b,'WEBP',quality=q,method=6)
        if b.tell()<=target or q<=55:break
        q-=6
    return b.getvalue(),im
def save_cover(raw):
    try:data,im=compress(raw)
    except Exception:abort(400,'ملف الصورة غير صالح')
    n=secrets.token_hex(8)
    open(f'{COV}/{n}.webp','wb').write(data)
    t=im.copy();t.thumbnail((300,450));t.save(f'{COV}/{n}_t.webp','WEBP',quality=75,method=6)
    return n+'.webp'
def rm(path):
    try:os.remove(path)
    except OSError:pass
def rm_cover(n):rm(f'{COV}/{n}');rm(f'{COV}/{n[:-5]}_t.webp')
@app.post('/api/admin/compress')
@admin
def preview():
    f=request.files.get('cover')
    if not f:abort(400,'لا توجد صورة')
    raw=f.read()
    try:data,im=compress(raw)
    except Exception:abort(400,'ملف الصورة غير صالح')
    import base64
    return jsonify(original=len(raw),compressed=len(data),saved=round(100*(1-len(data)/len(raw)),1),size=list(im.size),preview='data:image/webp;base64,'+base64.b64encode(data).decode())
# ---------- public ----------
def pub(r):
    d=dict(r)
    for k in('pdf_file','audio_file','video_file','video_url'):d['has_'+k.split('_')[0]]=d.pop(k) is not None
    return d
@app.get('/api/config')
def config():return jsonify(whatsapp=WA,currency=CUR)
@app.get('/api/categories')
def cats():return jsonify([dict(r) for r in db().execute('select * from categories order by name')])
@app.get('/api/books')
def books():
    rs=db().execute('select b.*,c.name category from books b left join categories c on c.id=b.category_id where active=1 order by id desc').fetchall()
    out=[]
    for r in rs:
        d=dict(r)
        d['versions']={k:d[k+'_price'] for k in('pdf','audio','video')if d[k+'_price'] is not None}
        for k in('pdf_file','audio_file','video_file','video_url','active'):d.pop(k)
        out.append(d)
    return jsonify(out)
@app.post('/api/orders')
def order():
    j=request.get_json(force=True);c=db();items=[];tot=0
    names={'pdf':'PDF','audio':'صوتي','video':'فيديو'}
    for it in j.get('items',[]):
        b=c.execute('select * from books where id=? and active=1',(it.get('book_id'),)).fetchone()
        t=it.get('type')
        if not b or t not in names or b[t+'_price'] is None:continue
        items.append(dict(book_id=b['id'],title=b['title'],type=t,label=names[t],price=b[t+'_price']));tot+=b[t+'_price']
    if not items:abort(400,'السلة فارغة')
    code='WRQ-'+time.strftime('%y%m%d')+'-'+secrets.token_hex(2).upper()
    c.execute('insert into orders(code,customer,items,total,created_at) values(?,?,?,?,?)',(code,(j.get('customer')or'').strip()[:80],json.dumps(items,ensure_ascii=False),tot,int(time.time())));c.commit()
    msg=f'مرحباً، أرغب بإتمام الطلب رقم {code}\n'+(f"الاسم: {j['customer']}\n" if j.get('customer') else '')+'\n'.join(f"• {i['title']} ({i['label']}): {i['price']:,} {CUR}" for i in items)+f'\n\nالإجمالي: {tot:,} {CUR}'
    return jsonify(code=code,total=tot,whatsapp=f'https://wa.me/{WA}?text='+__import__('urllib.parse').parse.quote(msg))
# ---------- admin ----------
@app.post('/api/admin/login')
def login():
    ip=request.headers.get('X-Forwarded-For',request.remote_addr or '').split(',')[0];n,t=FAIL.get(ip,(0,0))
    if n>=5 and time.time()-t<600:return jsonify(error='محاولات كثيرة، حاول بعد 10 دقائق'),429
    if hmac.compare_digest((request.get_json(force=True).get('password')or'').encode(),PW.encode()):
        session.permanent=True;session['admin']=1;FAIL.pop(ip,None);return jsonify(ok=1)
    FAIL[ip]=(n+1,time.time());time.sleep(1);return jsonify(error='كلمة المرور غير صحيحة'),401
@app.post('/api/admin/logout')
def logout():session.clear();return jsonify(ok=1)
@app.get('/api/admin/me')
def me():return jsonify(admin=bool(session.get('admin')))
@app.get('/api/admin/books')
@admin
def a_books():return jsonify([dict(r) for r in db().execute('select b.*,c.name category from books b left join categories c on c.id=b.category_id order by id desc')])
def fields():
    f=request.form
    def pr(k):
        v=f.get(k,'').strip();return int(float(v)) if v else None
    if not f.get('title','').strip():abort(400,'اسم الكتاب مطلوب')
    def num(k,d,t):
        try:return t(f.get(k) or d)
        except ValueError:abort(400,'قيمة رقمية غير صالحة')
    rt=min(5.0,max(0.0,num('rating',4.5,float)))
    return dict(rating=rt,rating_count=max(0,num('rating_count',0,int)),title=f['title'].strip(),author=f.get('author','').strip(),description=f.get('description','').strip(),category_id=int(f['category_id']) if f.get('category_id') else None,active=1 if f.get('active','1')=='1' else 0,pdf_price=pr('pdf_price'),audio_price=pr('audio_price'),video_price=pr('video_price'),video_url=f.get('video_url','').strip() or None)
def put(fo,exts):
    ext=os.path.splitext(fo.filename)[1].lower()
    if ext not in exts:abort(400,'نوع ملف غير مسموح: '+ext)
    n=secrets.token_hex(8)+ext;fo.save(f'{FIL}/{n}');return n
def book_save(bid=None):
    d=fields();c=db()
    old=c.execute('select * from books where id=?',(bid,)).fetchone() if bid else None
    if bid and not old:abort(404,'غير موجود')
    cv=request.files.get('cover')
    if cv and cv.filename:
        d['cover']=save_cover(cv.read())
        if old and old['cover']:rm_cover(old['cover'])
    for k,ex in(('pdf_file',('.pdf',)),('audio_file',('.mp3','.m4a','.wav','.ogg')),('video_file',('.mp4','.webm','.mov'))):
        fo=request.files.get(k)
        if fo and fo.filename:
            d[k]=put(fo,ex)
            if old and old[k]:rm(f'{FIL}/{old[k]}')
        elif request.form.get('remove_'+k)=='1':
            d[k]=None
            if old and old[k]:rm(f'{FIL}/{old[k]}')
    if bid:c.execute('update books set '+','.join(f'{k}=?' for k in d)+' where id=?',(*d.values(),bid))
    else:
        d['created_at']=int(time.time())
        bid=c.execute(f'insert into books({",".join(d)}) values({",".join("?"*len(d))})',tuple(d.values())).lastrowid
    c.commit();return jsonify(id=bid)
@app.post('/api/admin/books')
@admin
def b_new():return book_save()
@app.put('/api/admin/books/<int:bid>')
@admin
def b_upd(bid):return book_save(bid)
@app.delete('/api/admin/books/<int:bid>')
@admin
def b_del(bid):
    c=db();r=c.execute('select * from books where id=?',(bid,)).fetchone()
    if not r:abort(404,'غير موجود')
    if r['cover']:rm_cover(r['cover'])
    for k in('pdf_file','audio_file','video_file'):
        if r[k]:rm(f'{FIL}/{r[k]}')
    c.execute('delete from books where id=?',(bid,));c.commit();return jsonify(ok=1)
@app.get('/api/admin/files/<n>')
@admin
def a_file(n):return send_from_directory(FIL,n,as_attachment=True)
@app.route('/api/admin/categories',methods=['POST'])
@app.route('/api/admin/categories/<int:i>',methods=['PUT','DELETE'])
@admin
def a_cat(i=None):
    c=db();n=(request.get_json(silent=True)or{}).get('name','').strip()
    try:
        if request.method=='POST':c.execute('insert into categories(name) values(?)',(n,))
        elif request.method=='PUT':c.execute('update categories set name=? where id=?',(n,i))
        else:c.execute('update books set category_id=null where category_id=?',(i,));c.execute('delete from categories where id=?',(i,))
        c.commit()
    except sqlite3.IntegrityError:abort(400,'التصنيف موجود مسبقاً')
    return jsonify(ok=1)
@app.get('/api/admin/orders')
@admin
def a_orders():
    return jsonify([dict(r,items=json.loads(r['items'])) for r in db().execute('select * from orders order by id desc')])
@app.patch('/api/admin/orders/<int:i>')
@admin
def o_upd(i):
    c=db();j=request.get_json(force=True);o=c.execute('select * from orders where id=?',(i,)).fetchone()
    if not o:abort(404,'غير موجود')
    for k in('status','paid','delivered'):
        if k in j:c.execute(f'update orders set {k}=? where id=?',(j[k],i))
    if j.get('paid') and not o['paid']:
        for it in json.loads(o['items']):c.execute('update books set sales=sales+1 where id=?',(it['book_id'],))
    c.commit();return jsonify(ok=1)
@app.delete('/api/admin/orders/<int:i>')
@admin
def o_del(i):db().execute('delete from orders where id=?',(i,));db().commit();return jsonify(ok=1)
# ---------- pages ----------
S=os.path.join(B,'static')
@app.get('/')
def home():return send_from_directory(S,'store.html')
@app.get('/admin')
def adm():return send_from_directory(S,'admin.html')
@app.get('/static/<path:f>')
def st(f):return send_from_directory(S,f)
@app.get('/covers/<f>')
def cov(f):
    r=send_from_directory(COV,f);r.headers['Cache-Control']='public,max-age=31536000,immutable';return r
if __name__=='__main__':app.run(host='0.0.0.0',port=int(os.environ.get('PORT',5000)))
