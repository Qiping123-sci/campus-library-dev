from pathlib import Path
import sqlite3, secrets, os, re, hmac
from datetime import date,timedelta
from flask import Flask,request,render_template,redirect,session,g,abort,flash
from werkzeug.security import generate_password_hash,check_password_hash

app=Flask(__name__)
root=Path(__file__).parent.resolve()
store=Path(os.environ.get('LIBRARY_DATA',root/'instance'))
store.mkdir(parents=True,exist_ok=True)
key=store/'secret'
if not key.exists(): key.write_bytes(secrets.token_bytes(32))
app.config.update(SECRET_KEY=key.read_bytes(),SESSION_COOKIE_SAMESITE='Lax',MAX_CONTENT_LENGTH=32768)
def connect():
    if os.getenv("DATABASE_URL"):
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(os.environ["DATABASE_URL"],autocommit=True,row_factory=dict_row)
    db=sqlite3.connect(store/'library.sqlite',timeout=8,isolation_level=None)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db

def query(db,sql,args=()):
    if isinstance(db,sqlite3.Connection):
        return db.execute(sql,args)
    sql=sql.replace("instr(","strpos(")
    return db.execute(sql.replace("?","%s"),args)

def begin(db):
    if isinstance(db,sqlite3.Connection):
        db.execute("BEGIN IMMEDIATE")
    else:
        db.execute("BEGIN")
        db.execute("SELECT pg_advisory_xact_lock(76105)")

def insert_book(db,title,author,topic,amount):
    query(db,'INSERT INTO categories(name) VALUES(?) ON CONFLICT(name) DO NOTHING',(topic,))
    bid=query(db,'INSERT INTO books(title,author,category) SELECT ?,?,id FROM categories WHERE name=? RETURNING id',(title,author,topic)).fetchone()["id"]
    for _ in range(amount):
        query(db,'INSERT INTO copies(book) VALUES(?)',(bid,))

def setup():
    db=connect()
    schema=(root/'schema.sql').read_text(encoding='utf8')
    if isinstance(db,sqlite3.Connection):
        db.executescript(schema)
    else:
        for statement in schema.split(';')[1:]:
            if statement.strip():
                query(db,statement.replace('INTEGER PRIMARY KEY','SERIAL PRIMARY KEY'))
    begin(db)
    if not query(db,'SELECT 1 FROM books').fetchone():
        for row in [('活着','余华','文学',3),('三体','刘慈欣','科幻',2),('乡土中国','费孝通','社科',2),('算法图解','阿迪蒂亚·巴尔加瓦','计算机',1),('小王子','圣埃克苏佩里','文学',4),('时间简史','史蒂芬·霍金','科普',2),('边城','沈从文','文学',2),('人类简史','尤瓦尔·赫拉利','社科',1)]:
            insert_book(db,*row)
    db.commit()
    db.close()
setup()

@app.before_request
def before():
    if request.endpoint=='static':return
    g.db=connect()
    g.user=query(g.db,'SELECT * FROM users WHERE id=?',(session.get('uid'),)).fetchone()
    if 'token' not in session:session['token']=secrets.token_hex(24)
    if request.method=='POST' and not hmac.compare_digest(request.form.get('csrf','').encode(),session['token'].encode()):abort(400)
@app.teardown_request
def close(error):
    if 'db' in g:g.db.close()
@app.after_request
def headers(r):
    r.headers['Cache-Control']='no-store'
    r.headers['X-Frame-Options']='DENY'
    return r

@app.get('/')
def index():
    q=request.args.get('q','').strip()[:80]
    cat=request.args.get('cat','')
    books=query(g.db,"""SELECT b.*,c.name topic,count(*) total,sum(CASE WHEN l.id IS NULL THEN 1 ELSE 0 END) avail
    FROM books b JOIN categories c ON b.category=c.id JOIN copies x ON b.id=x.book
    LEFT JOIN loans l ON l.copy=x.id AND l.returned IS NULL
    WHERE (instr(b.title,?)>0 OR instr(b.author,?)>0) AND (?='' OR c.name=?) GROUP BY b.id,c.name ORDER BY b.id DESC""",(q,q,cat,cat)).fetchall()
    cats=[r['name'] for r in query(g.db,'SELECT name FROM categories ORDER BY id')]
    loans=[] if not g.user else query(g.db,"""SELECT l.*,b.title,b.author FROM loans l JOIN copies x ON x.id=l.copy
    JOIN books b ON b.id=x.book WHERE reader=? ORDER BY l.returned IS NOT NULL,l.id DESC""",(g.user['id'],)).fetchall()
    view=request.args.get('view','catalog')
    return render_template('index.html',books=books,cats=cats,loans=loans,q=q,cat=cat,view=view,today=str(date.today()))

@app.post('/account/<mode>')
def account(mode):
    if mode=='out':
        session.clear()
        return redirect('/')
    name=request.form.get('name','').strip()
    password=request.form.get('password','')
    if not re.fullmatch(r'[\w-]{2,24}',name) or not 8<=len(password)<=72:
        flash('用户名用 2–24 位文字、数字、下划线或短横线，密码用 8–72 位。')
        return redirect('/?view='+('register' if mode=='register' else 'login'))
    if mode=='register':
        created=query(g.db,'INSERT INTO users(name,hash) VALUES(?,?) ON CONFLICT(name) DO NOTHING',(name,generate_password_hash(password)))
        if not created.rowcount:
            flash('这个用户名已注册，请更换或登录。')
            return redirect('/?view=register')
    elif mode!='login':abort(404)
    u=query(g.db,'SELECT * FROM users WHERE name=?',(name,)).fetchone()
    if not u or not check_password_hash(u['hash'],password):
        flash('用户名或密码错误。')
        return redirect('/?view=login')
    session.clear()
    session['uid']=u['id']
    return redirect('/')

@app.post('/book')
def add():
    if not g.user or g.user['role']!='admin':abort(403)
    values=[request.form.get(k,'').strip() for k in ['title','author','topic']]
    count=request.form.get('count',0,type=int)
    if not all(0<len(x)<=60 for x in values) or not 1<=count<=30:abort(400)
    begin(g.db)
    insert_book(g.db,*values,count)
    g.db.commit()
    flash('已入库，可在馆藏中查看。')
    return redirect('/')

@app.post('/loan/<action>/<int:keyid>')
def loan(action,keyid):
    if not g.user:return redirect('/?view=login')
    db=g.db
    begin(db)
    uid=g.user['id']
    now=date.today()
    target='/?view=loans'
    if action=='borrow':
        copy=query(db,"""SELECT id FROM copies WHERE book=? AND NOT EXISTS
        (SELECT 1 FROM loans WHERE copy=copies.id AND returned IS NULL) ORDER BY id LIMIT 1""",(keyid,)).fetchone()
        active=query(db,'SELECT book FROM loans JOIN copies ON copies.id=loans.copy WHERE reader=? AND returned IS NULL',(uid,)).fetchall()
        if any(x['book']==keyid for x in active):msg='这本书已在你的借阅中。'
        elif len(active)>=5:msg='已借满 5 本，请先归还。'
        elif not copy:msg='暂无可借副本。'
        else:
            query(db,'INSERT INTO loans(reader,copy,borrowed,due) VALUES(?,?,?,?)',(uid,copy['id'],str(now),str(now+timedelta(days=30))))
            msg='借阅成功，请在 30 天内归还。'
    else:
        row=query(db,'SELECT * FROM loans WHERE id=? AND reader=? AND returned IS NULL',(keyid,uid)).fetchone()
        if not row:abort(404)
        if action=='return':
            query(db,'UPDATE loans SET returned=? WHERE id=?',(str(now),keyid))
            msg='已归还，馆藏已更新。'
        elif action=='renew' and not row['renewed'] and row['due']>=str(now):
            query(db,"UPDATE loans SET renewed=1,due=? WHERE id=?",(str(date.fromisoformat(row['due'])+timedelta(days=15)),keyid))
            msg='已续借 15 天。'
        else:abort(400)
    db.commit()
    flash(msg)
    return redirect(target)

if __name__=='__main__':
    from waitress import serve
    serve(app,host='127.0.0.1',port=8765)
