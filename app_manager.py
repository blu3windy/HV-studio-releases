# Copyright (c) 2026 blu3windy (https://github.com/blu3windy) — Proprietary Software. All Rights Reserved.
# Unauthorized copying, modification, rebranding, redistribution, or license bypass is strictly prohibited.
"""Per-machine media folders and the app updater: Git (fast-forward only) for a clone, a web feed (updater.py) for an installed app."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

import studio_paths as paths
import updater
import user_repo
import recovery

HERE=Path(__file__).resolve().parent
MACHINE=HERE/'data/machine_settings.json'
UPDATE_FILE=HERE/'data/app_update.json'
LOCK=threading.Lock()
PICK_LOCK=threading.Lock()
RUNNING=False

def read(path, default=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return {} if default is None else default

BOOT_VERSION=str(read(HERE/'app_version.json',{'version':'dev'}).get('version','dev'))

def atomic(path, value):
    recovery.write_json(path,value)

def settings():
    saved=read(MACHINE)
    products=saved.get('products') or paths.PRODUCTS
    return {'products':[{'id':pid,'label':p['label'],'sources':str(p['sources'])} for pid,p in products.items()],
            'default_product':saved.get('default_product',paths.DEFAULT_PRODUCT),
            'final_output':str(saved.get('final_output') or paths.FINAL_OUTPUT),
            'auto_update':bool(saved.get('auto_update',True)),
            'restart_required':any(str(p['sources'])!=str(paths.PRODUCTS.get(pid,{}).get('sources','')) or p['label']!=paths.PRODUCTS.get(pid,{}).get('label') for pid,p in products.items()) or set(products)!=set(paths.PRODUCTS) or str(saved.get('final_output') or paths.FINAL_OUTPUT)!=str(paths.FINAL_OUTPUT)}

def directory(value):
    if not isinstance(value,str) or not value.strip() or any(ord(c)<32 for c in value):raise ValueError('Nhập đường dẫn thư mục hợp lệ.')
    path=Path(value.strip()).expanduser()
    if not path.is_absolute():raise ValueError('Chọn đường dẫn thư mục đầy đủ trên máy này.')
    path=path.resolve()
    if path==Path(path.anchor):raise ValueError('Chọn một thư mục riêng, không chọn gốc ổ đĩa.')
    if path.exists() and not path.is_dir():raise ValueError('Đường dẫn đang trỏ đến một file.')
    return path

def overlaps(a,b):return a==b or a.is_relative_to(b) or b.is_relative_to(a)

def save_settings(body):
    with LOCK:
        saved=read(MACHINE)
        if 'auto_update' in body:
            if not isinstance(body['auto_update'],bool):raise ValueError('Tùy chọn tự cập nhật không hợp lệ.')
            saved['auto_update']=body['auto_update']
        if 'products' in body:
            rows=body['products']
            if not isinstance(rows,list) or not 1<=len(rows)<=5:raise ValueError('Cấu hình từ 1 đến 5 sản phẩm.')
            products={};folders=[];labels=set()
            for i,row in enumerate(rows):
                label=str(row.get('label','')).strip()
                if not label or len(label)>80:raise ValueError('Mỗi sản phẩm cần tên, tối đa 80 ký tự.')
                if label.casefold() in labels:raise ValueError('Tên sản phẩm đang bị trùng.')
                labels.add(label.casefold())
                pid=row.get('id') or ('product_'+str(i+1)+'_'+str(time.time_ns())[-6:])
                if not re.fullmatch(r'[a-z0-9_-]{1,64}',pid) or pid in products:raise ValueError('Mã sản phẩm bị trùng hoặc không hợp lệ.')
                folder=directory(row.get('sources'))
                if overlaps(folder,HERE):raise ValueError('Kho source phải nằm ngoài thư mục mã nguồn của app.')
                if any(overlaps(folder,other) for other in folders):raise ValueError('Kho source của các sản phẩm phải là các thư mục riêng, không lồng nhau.')
                folders.append(folder);products[pid]={'label':label,'sources':str(folder)}
            for project in (HERE/'data/projects').glob('*.json'):
                if project.name.startswith('._'):continue
                pid=read(project).get('product',paths.DEFAULT_PRODUCT)
                if pid not in products:raise ValueError('Sản phẩm '+pid+' đang có dự án. Giữ sản phẩm này trong danh sách để mở lại dự án.')
            output=directory(body.get('final_output'))
            if any(overlaps(output,p) for p in folders):raise ValueError('Thư mục final cần tách khỏi các kho source.')
            if overlaps(output,HERE) and not output.is_relative_to(HERE/'out'):raise ValueError('Không xuất final vào thư mục mã nguồn app.')
            for folder in [*folders,output]:
                folder.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryFile(dir=folder):pass
            aliases=saved.get('source_aliases',[])
            old=saved.get('products') or paths.PRODUCTS
            for pid,spec in old.items():
                if pid in products and Path(spec['sources']).resolve()!=Path(products[pid]['sources']).resolve():
                    alias={'product':pid,'old_source':str(Path(spec['sources']).resolve())}
                    if alias not in aliases:aliases.append(alias)
            saved.update(products=products,final_output=str(output),source_aliases=aliases,
                         default_product=body.get('default_product') if body.get('default_product') in products else next(iter(products)))
        atomic(MACHINE,saved)
        return {'ok':True,**settings()}

_MEDIA_VID = {'.mp4', '.mov', '.mkv', '.m4v', '.webm', '.avi'}
_MEDIA_IMG = {'.jpg', '.jpeg', '.png', '.webp', '.heic'}


def _quick_roots():
    home = Path.home()
    roots = []
    seen = set()

    def add(label, path):
        try:
            p = Path(path)
            if not p.is_dir():
                return
            key = os.path.normcase(str(p.resolve()))
            if key in seen:
                return
            seen.add(key)
            roots.append({'label': label, 'path': str(p.resolve())})
        except Exception:
            pass

    add('🏠 Home', home)
    add('🖥 Desktop', home / 'Desktop')
    add('⬇ Downloads', home / 'Downloads')
    add('📄 Documents', home / 'Documents')
    if sys.platform == 'darwin':
        vols = Path('/Volumes')
        if vols.is_dir():
            try:
                for entry in sorted(vols.iterdir(), key=lambda x: x.name.lower()):
                    if entry.is_dir() and not entry.name.startswith('.'):
                        add('💾 ' + entry.name, entry)
            except OSError:
                pass
        add('📁 /', Path('/'))
    elif os.name == 'nt':
        for ch in 'CDEFGHIJKLMNOPQRSTUVWXYZ':
            drv = Path(f'{ch}:\\')
            if drv.is_dir():
                add(f'💾 Ổ {ch}:', drv)
    return roots


def list_directory(path=''):
    """Duyệt thư mục ngay trên web (không cần tkinter/osascript nên không bao giờ bị đơ hay tụt cửa sổ trên macOS)."""
    raw = str(path or '').strip().strip('"')
    target = Path(raw).expanduser() if raw else Path.home()
    try:
        if not target.exists() or not target.is_dir():
            target = Path.home()
        target = target.resolve()
    except Exception:
        target = Path.home().resolve()

    dirs = []
    videos = 0
    images = 0
    error = ''

    def _scan():
        nonlocal videos, images, error
        try:
            with os.scandir(target) as it:
                for entry in it:
                    name = entry.name
                    if not name or name.startswith('.') or name in ('$RECYCLE.BIN', 'System Volume Information'):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=True):
                            dirs.append({'name': name, 'path': entry.path})
                        elif entry.is_file(follow_symlinks=True):
                            ext = os.path.splitext(name)[1].lower()
                            if ext in _MEDIA_VID:
                                videos += 1
                            elif ext in _MEDIA_IMG:
                                images += 1
                    except OSError:
                        continue
        except PermissionError:
            error = 'Chưa có quyền đọc thư mục này (trên macOS: vào System Settings → Privacy & Security → Files and Folders để bật cho HV Studio).'
        except OSError as exc:
            error = str(exc)

    worker = threading.Thread(target=_scan, daemon=True)
    worker.start()
    worker.join(timeout=3.5)
    if worker.is_alive():
        error = 'macOS đang chờ bạn bấm «Allow / Cho phép» trên hộp thoại hỏi quyền truy cập thư mục này (nếu bị che hãy nhìn sau cửa sổ trình duyệt), rồi bấm «Thử lại».'

    dirs.sort(key=lambda d: d['name'].lower())
    parent = str(target.parent) if target.parent != target else ''
    return {
        'ok': True,
        'current': str(target),
        'parent': parent,
        'roots': _quick_roots(),
        'dirs': dirs,
        'videos': videos,
        'images': images,
        'error': error,
    }


def make_directory(parent, name):
    base = Path(str(parent or '').strip()).expanduser().resolve()
    clean = re.sub(r'[\\/:*?"<>|]+', '_', str(name or '').strip()).strip('. ')
    if not clean:
        raise ValueError('Tên thư mục không hợp lệ.')
    if not base.is_dir():
        raise ValueError('Thư mục cha không tồn tại.')
    new_dir = (base / clean).resolve()
    if not new_dir.is_relative_to(base):
        raise ValueError('Đường dẫn thư mục không hợp lệ.')
    new_dir.mkdir(parents=False, exist_ok=True)
    return {'ok': True, 'path': str(new_dir)}


def pick_folder(initial=''):
    if not PICK_LOCK.acquire(blocking=False):raise ValueError('Đang có cửa sổ chọn thư mục mở trên máy.')
    try:
        if sys.platform=='darwin':
            # Trên macOS, tkinter filedialog gắn vào cửa sổ r.withdraw() khiến hộp thoại bị tụt xuống đáy màn hình (không có thanh kéo).
            # Dùng osascript 'choose folder' bản địa để luôn hiện giữa màn hình, có thanh tiêu đề kéo được và mở sẵn thư mục Home.
            script=(
                'on run argv\n'
                '  set initDir to item 1 of argv\n'
                '  activate\n'
                '  try\n'
                '    if initDir is not "" then\n'
                '      try\n'
                '        set f to choose folder with prompt "Chọn thư mục cho HV Studio" default location (POSIX file initDir)\n'
                '      on error number -128\n'
                '        return ""\n'
                '      on error\n'
                '        set f to choose folder with prompt "Chọn thư mục cho HV Studio" default location (path to home folder)\n'
                '      end try\n'
                '    else\n'
                '      set f to choose folder with prompt "Chọn thư mục cho HV Studio" default location (path to home folder)\n'
                '    end if\n'
                '    return POSIX path of f\n'
                '  on error number -128\n'
                '    return ""\n'
                '  end try\n'
                'end run\n'
            )
            result=subprocess.run(['osascript','-e',script,'--',initial or ''],capture_output=True,text=True,encoding='utf-8',timeout=180)
            if result.returncode:
                if '-128' in (result.stderr or ''):return ''
                raise ValueError('Không mở được cửa sổ chọn thư mục. Có thể dán đường dẫn vào ô.')
            picked=result.stdout.strip()
            return picked.rstrip('/') if len(picked)>1 else picked
        code='import tkinter as t;from tkinter import filedialog;import sys; r=t.Tk();r.withdraw();r.attributes("-topmost",True); print(filedialog.askdirectory(parent=r,title="Chọn thư mục cho HV Studio",initialdir=sys.argv[1] or None));r.destroy()'
        options={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
        result=subprocess.run([sys.executable,'-c',code,initial],capture_output=True,encoding='utf-8',timeout=180,**options)
        if result.returncode:raise ValueError('Không mở được cửa sổ chọn thư mục. Có thể dán đường dẫn vào ô.')
        return result.stdout.strip()
    finally:PICK_LOCK.release()

def checkout_dir():
    """Git checkout containing this runtime, including the developer source layout."""
    if HERE.name == 'app' and (HERE.parent/'packaging/make_update.py').is_file() and (HERE.parent/'.git').exists():
        return HERE.parent
    return HERE


def git(*args,timeout=35):
    env={**os.environ,'GIT_TERMINAL_PROMPT':'0'}
    root=checkout_dir()
    result=subprocess.run(['git','-c','safe.directory='+str(root),*args],cwd=root,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout,env=env)
    if result.returncode:raise ValueError('Git: '+(result.stderr.strip() or result.stdout.strip())[-600:])
    return result.stdout.strip()

def dirty_files():return git('status','--porcelain','--untracked-files=normal').splitlines()

def version_info():
    if user_repo.is_user_repo(HERE):
        info=user_repo.info(HERE)   # bản cài: repo Git của người dùng (user_repo.py)
        info['running_version']=BOOT_VERSION
        return info
    manifest=read(HERE/'app_version.json',{'version':'dev','channel':'main'})
    info={'version':manifest.get('version','dev'),'running_version':BOOT_VERSION,'channel':manifest.get('channel','main'),'auto_update':bool(read(MACHINE).get('auto_update',True)),'git_available':False}
    if (checkout_dir()/'.git').exists():   # an installed app never calls git: on a clean Mac that pops up "install developer tools"
        try:
            commit=git('rev-parse','HEAD');branch=git('branch','--show-current');remote=git('remote','get-url','origin')
            info.update(commit=commit,short_commit=commit[:8],branch=branch,repository=remote,git_available=True,dirty=bool(dirty_files()))
        except (ValueError,OSError,subprocess.TimeoutExpired) as error:info['error']=str(error)
    if not info['git_available']:
        info['feed']=updater.feed_url(HERE)
        info['has_license_key']=bool(updater.get_license_key(HERE))
        info['license_required']=bool(updater.gateway_base(HERE))
        if not info['feed']:info.setdefault('error','Bản cài này chưa được gắn nơi nhận bản cập nhật.')
    return info


def license_status():
    dev = (not user_repo.is_user_repo(HERE)) and (checkout_dir()/'.git').exists()
    st = updater.license_status(HERE)
    st['dev_checkout'] = dev
    if dev:
        st['required'] = False
    return st


def save_license(key):
    res = updater.verify_license_key(HERE, key)
    return {**license_status(), **res}


def ensure_license_background():
    """Tự nhận key chuyển tiếp âm thầm cho máy cài cũ ngay sau khi lên v1.8.0 (không chặn mở app)."""
    try:
        st = license_status()
        if st.get('dev_checkout') or not st.get('required') or st.get('has_key'):
            return
        updater.claim_license_key(HERE)
    except Exception:
        pass

def check_update():
    if user_repo.is_user_repo(HERE):
        info=user_repo.check(HERE)
        if recovery.blocked(HERE,info):
            info.update(available=False,can_update=False,notes='Studio đã quay về bản chạy được. Đợi bản vá tiếp theo.')
        return info
    info=version_info()
    if not info['git_available']:
        info={**info,**updater.check(HERE),'git_available':False}
        if recovery.blocked(HERE,info):
            info.update(available=False,can_update=False,notes='Studio đã quay về bản chạy được. Đợi bản vá tiếp theo.')
        return info
    branch=info['channel']
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_/-]*',branch):raise ValueError('Nhánh phát hành không hợp lệ.')
    if info['branch']!=branch:raise ValueError('App đang ở nhánh '+info['branch']+'. Chuyển về nhánh phát hành '+branch+' để cập nhật.')
    git('fetch','origin',branch,timeout=60)
    target=git('rev-parse','refs/remotes/origin/'+branch)
    ahead=int(git('rev-list','--count','refs/remotes/origin/'+branch+'..HEAD'))
    behind=int(git('rev-list','--count','HEAD..refs/remotes/origin/'+branch))
    latest=read(HERE/'app_version.json')
    manifest_path=(HERE/'app_version.json').relative_to(checkout_dir()).as_posix()
    try:latest=json.loads(git('show',target+':'+manifest_path))
    except ValueError:pass
    changed=dirty_files()
    info.update(latest_commit=target,latest_version=latest.get('version','unknown'),available=behind>0,behind=behind,ahead=ahead,
                can_update=behind>0 and not ahead and not changed,dirty=bool(changed),changed_files=changed[:15])
    return info

def update_status():return read(UPDATE_FILE,{'phase':'idle','message':'Chưa chạy cập nhật.'})
def progress(phase,message,**extra):atomic(UPDATE_FILE,{'phase':phase,'message':message,'updated':time.time(),**extra})

def start_update(restart, port=None):
    global RUNNING
    with LOCK:
        if RUNNING:raise ValueError('App đang cập nhật. Đợi lượt hiện tại hoàn tất.')
        RUNNING=True
    progress('checking','Đang kiểm tra bản mới…')
    def run():
        global RUNNING
        try:
            info=check_update()
            if (port is not None and info.get('source') in ('repo','feed') and info.get('can_update')
                    and recovery.supported(HERE)):
                safe,python=recovery.configure(HERE,port,create_shortcut=False)
                token=secrets.token_urlsafe(24)
                (safe/'update-request').write_text(token,encoding='ascii')
                progress('restarting','Đang chuyển sang bộ cập nhật độc lập…')
                recovery.hand_over(safe,python,token)
                restart(external=True)
                return
            if info.get('source')=='repo':
                if not info['available']:progress('done','App đang ở bản mới nhất.',commit=info.get('commit'));return
                target=user_repo.install(HERE,info,progress)
                progress('restarting','Đã cập nhật. Đang mở lại app…',target=target)
                restart(sys.executable);return
            if info.get('source')=='feed':
                if not info['available']:progress('done','App đang ở bản mới nhất.');return
                if info['needs_installer']:raise ValueError('Bản '+info['latest_version']+' đổi thư viện đi kèm: tải bộ cài mới và cài đè (dự án vẫn giữ).')
                updater.install(HERE,info,progress)
                progress('restarting','Đã cập nhật. Đang mở lại app…',target=info['latest_version'])
                restart(sys.executable);return
            if info['dirty']:raise ValueError('Máy này đang có mã nguồn sửa dở. Commit và đẩy lên Git trước khi cập nhật; app giữ nguyên các file đó.')
            if info['ahead']:raise ValueError('Nhánh trên máy có commit chưa có trên Git. Đẩy commit lên origin trước khi cập nhật.')
            if not info['available']:
                progress('done','App đang ở bản mới nhất.',commit=info['commit']);return
            target=info['latest_commit'];progress('downloading','Đang lấy và kiểm tra bản '+target[:8]+'…',target=target)
            with tempfile.TemporaryDirectory(prefix='clone-update-') as tmp:
                archive=Path(tmp)/'release.tar'
                git('archive','--format=tar','--output='+str(archive),target)
                stage=Path(tmp)/'release';stage.mkdir()
                with tarfile.open(archive) as bundle:bundle.extractall(stage,filter='data')
                # Syntax-check release code without executing it or touching user files.
                for source in stage.rglob('*.py'):compile(source.read_bytes(),str(source),'exec')
                interpreter=sys.executable
                current_req=(HERE/'requirements.txt').read_bytes() if (HERE/'requirements.txt').exists() else b''
                runtime=stage / HERE.relative_to(checkout_dir())
                next_req=(runtime/'requirements.txt').read_bytes() if (runtime/'requirements.txt').exists() else b''
                if current_req!=next_req:
                    progress('dependencies','Đang cập nhật thư viện trong môi trường riêng của app…',target=target)
                    env=checkout_dir()/'.venv'
                    if not env.exists():subprocess.run([sys.executable,'-m','venv',str(env)],check=True,timeout=180,capture_output=True)
                    interpreter=str(env/('Scripts/python.exe' if os.name=='nt' else 'bin/python'))
                    result=subprocess.run([interpreter,'-m','pip','install','-r',str(runtime/'requirements.txt')],capture_output=True,text=True,timeout=600)
                    if result.returncode:raise ValueError('Không cài được thư viện bản mới; mã nguồn chưa thay đổi. '+result.stderr[-300:])
                if dirty_files() or git('rev-parse','HEAD')!=info['commit']:raise ValueError('Mã nguồn vừa thay đổi trong lúc tải. Dừng cập nhật để giữ phần sửa.')
                # ff-only refuses divergent history. Never reset, clean, stash or overwrite owner edits.
                git('merge','--ff-only',target)
            progress('restarting','Đã cập nhật. Đang mở lại app…',target=target)
            restart(interpreter)
        except Exception as error:progress('error',str(error),prompt=getattr(error,'prompt',''))
        finally:RUNNING=False
    threading.Thread(target=run,daemon=True).start()
    return {'ok':True,'phase':'checking'}

def finish_restart():
    state=update_status()
    if state.get('phase')=='restarting':progress('done','Đã cập nhật và khởi động lại app.',commit=state.get('target'))

def spawn_restart(port,python=None):
    helper=HERE/'build/app-restart.py';helper.parent.mkdir(parents=True,exist_ok=True)
    helper.write_text('import os,socket,subprocess,sys,time\nport=int(sys.argv[1]); exe=sys.argv[2]; root=sys.argv[3]\nfor _ in range(120):\n try:\n  c=socket.create_connection(("127.0.0.1",port),timeout=.3);c.close();time.sleep(.25)\n except OSError:break\nelse:sys.exit(1)\ntime.sleep(.6)\nenv=dict(os.environ);env.pop("CLONE_STUDIO_NO_AUTOINDEX",None)\nopts={"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}\nwith open(os.path.join(root,"data","app-server.log"),"a",encoding="utf-8") as log:subprocess.Popen([exe,os.path.join(root,"server.py")],cwd=root,env=env,stdout=log,stderr=log,**opts)\n',encoding='utf-8')
    options={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {'start_new_session':True}
    subprocess.Popen([sys.executable,str(helper),str(port),python or sys.executable,str(HERE)],cwd=HERE,**options)
