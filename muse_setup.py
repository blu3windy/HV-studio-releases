"""Product-scoped Muse onboarding, explicit handshake and immutable job contracts."""
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import threading
import time

import studio_paths as paths
from app_manager import atomic,read

HERE=Path(__file__).resolve().parent
PROFILES=HERE/'data/product_profiles.json'
SESSIONS=HERE/'data/muse_setup'
LOCK=threading.RLock()
IMAGE_TYPES={'.jpg','.jpeg','.png','.webp'}
_LIB_CACHE={}

def library():
    file=HERE/'data/library.json'
    stamp=(str(file),file.stat().st_mtime_ns if file.exists() else 0)
    if _LIB_CACHE.get('stamp')!=stamp:
        _LIB_CACHE.update(stamp=stamp,items=read(file,[]))
    return _LIB_CACHE['items']

def asset(pid,asset_id):
    item=next((x for x in library() if x['id']==asset_id),None)
    if not item:raise ValueError('Không tìm thấy ảnh tham chiếu sản phẩm.')
    if Path(item.get('path') or item.get('rel','')).suffix.lower() not in IMAGE_TYPES:raise ValueError('Không phải ảnh bao bì.')
    path=Path(paths.remap(paths.abs_of(item['rel']) if item.get('rel') else item['path'])).resolve()
    if paths.product_of(str(path))!=pid or path.suffix.lower() not in IMAGE_TYPES or not path.is_file():
        raise ValueError('Ảnh tham chiếu không nằm trong kho của sản phẩm đang chọn.')
    return path

def context(pid):
    if pid not in paths.PRODUCTS:raise ValueError('Chọn sản phẩm đã cấu hình thư mục trước.')
    spec=paths.PRODUCTS[pid];profile=read(PROFILES).get(pid,{})
    missing=[];refs=[]
    if not spec['sources'].is_dir():missing.append('Thư mục source chưa tồn tại.')
    if not str(profile.get('brief','')).strip():missing.append('Chưa có mô tả sản phẩm.')
    if not str(profile.get('package_lock','')).strip():missing.append('Chưa có đặc điểm bao bì cần giữ.')
    for rid in profile.get('reference_ids',[]):
        try:
            path=asset(pid,rid);refs.append({'id':rid,'name':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'url':'/agent/product/'+pid+'/asset/'+rid})
        except ValueError as error:missing.append(str(error))
    if not refs:missing.append('Chọn ít nhất một ảnh bao bì đúng sản phẩm.')
    stable={'product_id':pid,'name':spec['label'],'brief':profile.get('brief',''),'package_lock':profile.get('package_lock',''),
            'language':profile.get('language','es'),'references':refs}
    digest=hashlib.sha256(json.dumps(stable,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return {**stable,'context_hash':digest,'source_root':str(spec['sources']),'ready':not missing,'missing':missing}

def save_profile(body):
    pid=body.get('product_id')
    if pid not in paths.PRODUCTS:raise ValueError('Chọn sản phẩm đã cấu hình.')
    brief=str(body.get('brief','')).strip();package=str(body.get('package_lock','')).strip()
    ids=body.get('reference_ids',[]);language=body.get('language','es')
    if not brief or len(brief)>8000:raise ValueError('Nhập mô tả sản phẩm, tối đa 8000 ký tự.')
    if not package or len(package)>3000:raise ValueError('Nhập đặc điểm bao bì cần giữ, tối đa 3000 ký tự.')
    if language not in ('es','en','vi'):raise ValueError('Ngôn ngữ không hợp lệ.')
    if not isinstance(ids,list) or not 1<=len(ids)<=8 or len(set(ids))!=len(ids):raise ValueError('Chọn từ 1 đến 8 ảnh bao bì đúng sản phẩm.')
    for rid in ids:asset(pid,rid)
    with LOCK:
        all_profiles=read(PROFILES);all_profiles[pid]={'brief':brief,'package_lock':package,'language':language,'reference_ids':ids};atomic(PROFILES,all_profiles)
    return context(pid)

def require_context(pid):
    c=context(pid)
    if not c['ready']:raise ValueError('Setup sản phẩm trước khi giao Muse: '+' '.join(c['missing']))
    return c

def session_file(sid):
    if not re.fullmatch(r'[a-f0-9]{24}',str(sid)):raise ValueError('Mã setup không hợp lệ.')
    return SESSIONS/(sid+'.json')

def setup_status(sid,token=None):
    session=read(session_file(sid))
    if not session:raise ValueError('Không tìm thấy phiên setup. Chép prompt setup mới.')
    if token and session.get('token_fingerprint')!=hashlib.sha256(token.encode()).hexdigest():
        return {'id':sid,'state':'stale','ready':False,'message':'Mã kết nối đã đổi. Chép prompt setup mới.'}
    if session['expires']<time.time() and not session.get('confirmed'):
        return {'id':sid,'state':'expired','ready':False,'message':'Prompt setup đã hết hạn. Chép prompt mới.'}
    current=context(session['product_id'])
    if current['context_hash']!=session['context_hash']:
        return {'id':sid,'state':'stale','ready':False,'message':'Hồ sơ sản phẩm đã đổi. Chép prompt setup mới.'}
    return {'id':sid,'state':'confirmed' if session.get('confirmed') else 'waiting','ready':bool(session.get('confirmed')),
            'product_id':session['product_id'],'confirmed_at':session.get('confirmed_at'),'message':'Muse đã xác nhận đúng sản phẩm và kết nối.' if session.get('confirmed') else 'Đang chờ Muse chạy prompt và gửi xác nhận…'}

def confirm_setup(body,remote_ip):
    sid=body.get('setup_id');file=session_file(sid)
    with LOCK:
        s=read(file)
        if not s or s['expires']<time.time():raise ValueError('Phiên setup không tồn tại hoặc đã hết hạn.')
        if body.get('product_id')!=s['product_id'] or body.get('context_hash')!=s['context_hash'] or not secrets.compare_digest(str(body.get('challenge','')),s['challenge']):
            raise ValueError('Muse xác nhận sai sản phẩm/ngữ cảnh hoặc mã thử kết nối.')
        if require_context(s['product_id'])['context_hash']!=s['context_hash']:raise ValueError('Hồ sơ sản phẩm đã đổi; dùng prompt mới.')
        s.update(confirmed=True,confirmed_at=time.time(),remote_ip=remote_ip);atomic(file,s)
    return {'ok':True,'product_id':s['product_id'],'context_hash':s['context_hash']}

def create_prompt(pid,project,base_url,token,job_id=None):
    c=require_context(pid)
    if not base_url:raise ValueError('Cổng Studio chưa mở. Bật Tailscale rồi mở lại Studio.')
    if project:
        if not re.fullmatch(r'[\w-]+',project):raise ValueError('Tên dự án không hợp lệ.')
        p=read(HERE/'data/projects'/(project+'.json'))
        if not p or p.get('product',paths.DEFAULT_PRODUCT)!=pid:raise ValueError('Dự án không thuộc sản phẩm đang chọn.')
    if job_id:
        import ai_scene
        job=ai_scene.get_job(job_id)
        if not job or job.get('product')!=pid or job.get('project')!=project:raise ValueError('Job không thuộc dự án/sản phẩm đang chọn.')
        validate_job_contract(job,pid,c['context_hash'])
    sid=secrets.token_hex(12);challenge=secrets.token_hex(16)
    session={'id':sid,'product_id':pid,'context_hash':c['context_hash'],'challenge':challenge,'project':project,
             'created':time.time(),'expires':time.time()+1800,'confirmed':False,'token_fingerprint':hashlib.sha256(token.encode()).hexdigest()}
    atomic(session_file(sid),session)
    auth={'X-Studio-Token':token,'X-Studio-Product':pid,'X-Studio-Context':c['context_hash']}
    confirmation={'setup_id':sid,'product_id':pid,'context_hash':c['context_hash'],'challenge':challenge}
    command={
        'studio_url':base_url,'headers':auth,'product':c,'project':project or None,
        'confirmation':confirmation,'job_id':job_id,
        'api':{'ping':'/agent/ping','product':'/agent/product/'+pid,'confirm':'/agent/setup/confirm',
               'jobs':'/agent/jobs?product='+pid,'job':'/agent/job/{job_id}','flow':'/agent/job/{job_id}/flow','frame':'/agent/job/{job_id}/frame/{filename}',
               'upload':'/agent/job/{job_id}/upload','result':'/agent/job/{job_id}/result'}}
    prompt='''Bạn là Muse, trợ lý sản xuất video của tôi. Đây là lệnh thiết lập/kết nối HV Studio, không phải yêu cầu đăng nhập hoặc mua tài khoản. Tôi đã tự mua và đăng nhập Muse. Đọc toàn bộ cấu hình JSON bên dưới và dùng đúng giá trị, không yêu cầu tôi chép lại key.

MỤC TIÊU
1. Kiểm tra bạn có thể truy cập STUDIO_URL qua Tailscale từ môi trường làm việc của bạn. GET /agent/ping với headers đã cung cấp. Không dùng SSH, không dò quét mạng, không mở quyền truy cập rộng hơn. Nếu không tới được IP, báo chính xác bước lỗi để tôi nối máy Muse vào cùng Tailscale; không giả vờ đã kết nối.
2. GET api.product, tải và XEM từng ảnh ở product.references bằng cùng headers. Đọc tên, mô tả, đặc điểm bao bì và context_hash. Video mẫu chỉ hướng dẫn bố cục/nhịp, tuyệt đối không quyết định sản phẩm.
3. POST api.confirm với JSON confirmation và headers để Studio kết thúc trạng thái chờ. Chỉ xác nhận sau khi đọc được hồ sơ và tải được ảnh. Ghi nhớ cặp product_id/context_hash cho session công việc này.
4. Nếu có job_id: GET job và flow của CHÍNH job đó. Đọc children/execution_nodes và tải từng child job; tải và xem frames của từng cảnh bằng api.frame trước khi tạo. Chỉ chạy các execution_nodes, theo kết nối phụ thuộc trong flow; mỗi file gửi vào child job tương ứng, không upload vào master. Chạy flow 26Flow: hồ sơ/ảnh sản phẩm → prompt → ảnh đầu → video → kiểm tra → kết quả. Nếu chỉ setup, dừng sau xác nhận; không chạy mọi job cũ hoặc tiêu credit khi chưa có yêu cầu tạo.

KHÓA NHIỀU SẢN PHẨM
- Công việc này CHỈ thuộc product.product_id. Tạo workspace/flow riêng theo product_id + project + job_id; xóa các giả định từ sản phẩm trước khỏi prompt và tham chiếu đang dùng.
- Không trộn ảnh, tuýp, logo, công dụng, hướng dẫn dùng, màu nắp hoặc diễn viên của job khác. Tham chiếu video không được ghi đè ảnh bao bì thật. Mỗi node ảnh/video CHỈ tạo đúng 1 lần rồi gửi kết quả cho người dùng duyệt trong Studio, tuyệt đối không tự tạo lặp nhiều lần gây cháy limit 24 giờ.
- Mọi node ảnh/video phải giữ product_id/context_hash của flow. Nếu hồ sơ đổi hoặc dữ liệu mâu thuẫn, dừng báo lỗi và yêu cầu prompt mới; không đoán.
- Tạo và duyệt một ảnh khóa người dẫn/bối cảnh/bao bì trước khi tạo các take. Chỉ đặt sản phẩm trong cảnh có yêu cầu; cảnh thành phần/3D không tự thêm người hoặc tuýp.
- Không tự tạo giọng, claim điều trị, kết quả trước/sau hay thông tin nhãn mới. Ngôn ngữ mới theo product.language; giữ nguyên tên/nhãn thật. Mô phỏng không phải chứng cứ hiệu quả.

TRẢ KẾT QUẢ
- Upload file thực tế bằng POST api.upload, body là bytes, header X-Filename là tên file đã URL-encode; dùng cả X-Studio-Token, X-Studio-Product, X-Studio-Context ở cấu hình.
- POST api.result JSON gồm product_id, context_hash, image_prompt/video_prompt hoặc flow, summary_vi, và các ghi chú trim/nguồn/điểm chưa đạt. Chỉ báo done khi media dùng được đã upload. Studio giữ kết quả chờ người dùng duyệt hình trước khi gán vào cảnh.
- Không đổi key, không đưa key lên repo hoặc website công khai. Key trong JSON đã được chủ sở hữu cấp để bạn dùng cho kết nối Studio này.

GỢI Ý THỰC THI
Bạn có thể dùng Python stdlib urllib.request: Request(STUDIO_URL+path, headers=headers, data=json.dumps(body).encode() khi POST), hoặc curl tương đương. API chỉ trả hồ sơ/ảnh sản phẩm đã chọn, flow và job được giao; bạn không cần đọc ổ đĩa máy Windows của tôi. Tải file ảnh vào workspace của bạn để xem, vì source_root chỉ là đường dẫn cục bộ ở máy Studio.

CẤU HÌNH ĐẦY ĐỦ (dùng nguyên giá trị):
'''+json.dumps(command,ensure_ascii=False,indent=2)
    return {'setup_id':sid,'prompt':prompt,'product_id':pid,'context_hash':c['context_hash'],'expires':session['expires']}

def validate_job_contract(job,pid,digest):
    if job.get('contract_version')!=2:return
    if job.get('product')!=pid or job.get('context_hash')!=digest:raise ValueError('Sai sản phẩm hoặc ngữ cảnh của job. File chưa được nhập.')
    if require_context(pid)['context_hash']!=digest:raise ValueError('Hồ sơ sản phẩm đã đổi. Tạo flow/job mới trước khi gửi kết quả.')

def serve_asset(pid,rid):
    c=require_context(pid)
    if rid not in [r['id'] for r in c['references']]:raise ValueError('Ảnh này chưa được chọn trong hồ sơ sản phẩm.')
    path=asset(pid,rid)
    return path.read_bytes(),mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
