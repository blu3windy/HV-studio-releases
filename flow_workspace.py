"""26Flow-compatible graphs, product-bound snapshots and Muse dispatch."""
import base64
import json
import mimetypes
from pathlib import Path
import re
import secrets
import hashlib

from app_manager import atomic,read
import muse_setup
import project_storage
import studio_paths

HERE=Path(__file__).resolve().parent
FLOW_DIR=HERE/'data/director_flows'
TYPES={'prompt','negativePrompt','textAppend','textConcat','imageInput','references','generateImage','imageResize','preview','generateVideo','timeline'}

def project(name):
    if not re.fullmatch(r'[\w-]+',str(name)):raise ValueError('Tên dự án không hợp lệ.')
    p=read(HERE/'data/projects'/(name+'.json'))
    if not p or not p.get('slots'):raise ValueError('Mở dự án có cảnh trước khi tạo flow.')
    return studio_paths.remap_tree(p)

def location(name,scope):
    project(name)
    if scope!='all' and not re.fullmatch(r'\d+',str(scope)):raise ValueError('Phạm vi flow không hợp lệ.')
    return FLOW_DIR/name/(str(scope)+'.json')

def lock_text(c):
    """Short, positive natural-English product lock (no raw JSON, no long negative checklists that make Muse self-retry)."""
    parts = []
    name = str(c.get('name') or '').strip()
    pkg = str(c.get('package_lock') or '').strip()
    brief = str(c.get('brief') or '').strip()
    if name:
        parts.append(f'Product: {name}.')
    if pkg:
        parts.append(f'Appearance (match attached product photo): {pkg[:420]}')
    elif brief:
        parts.append(f'Context: {brief[:320]}')
    return '\n'.join(parts)

def _default_scene_visual(s, c):
    visual = str((s.get('analysis') or {}).get('visual') or '').strip()
    if visual:
        return visual
    import ai_scene
    t = str(s.get('type') or '').strip()
    tpl = ai_scene.TYPE_DESC.get(t) or ai_scene.TYPE_DESC['']
    return tpl.format(product=c.get('name') or 'the product')

def _img_data_url(path):
    p = Path(str(path))
    mime = mimetypes.guess_type(p.name)[0] or 'image/jpeg'
    return 'data:' + mime + ';base64,' + base64.b64encode(p.read_bytes()).decode('ascii')


def apply_continuity_to_graph(graph, p, indexes, setting_refs=None, chain_frames=None, chain_mode='direct'):
    """Attach project-level Scene Lock (1-2 room refs) and optional Chain Last Frame start frames to a 26Flow graph."""
    import ai_scene
    nodes = graph.setdefault('nodes', [])
    edges = graph.setdefault('edges', [])
    by_id = {n['id']: n for n in nodes}

    # 1. Clean any prior setting_ref_* nodes & edges so repeated plans never duplicate nodes
    old_sr = {n['id'] for n in nodes if n.get('id', '').startswith('setting_ref_') or n.get('data', {}).get('studioSettingRef')}
    if old_sr:
        nodes[:] = [n for n in nodes if n['id'] not in old_sr]
        edges[:] = [e for e in edges if e.get('source') not in old_sr and e.get('target') not in old_sr]
        by_id = {n['id']: n for n in nodes}

    # Resolve up to 2 Scene Lock setting reference images (explicit override or persisted project['settingRefs'])
    prod = p.get('product', studio_paths.DEFAULT_PRODUCT)
    raw_srefs = p.get('settingRefs') if setting_refs is None else setting_refs
    resolved_srefs = []
    seen_fn = set()
    for sr in (raw_srefs or [])[:2]:
        try:
            rec = ai_scene._resolve_image_ref(sr, product=prod)
            if rec['filename'] not in seen_fn and Path(rec['path']).is_file():
                seen_fn.add(rec['filename'])
                resolved_srefs.append(rec)
        except Exception:
            continue

    if resolved_srefs:
        for k, rec in enumerate(resolved_srefs):
            nid = f'setting_ref_{k}'
            node_obj = {
                'id': nid, 'type': 'imageInput', 'x': -460, 'y': -420 - k * 280,
                'data': {
                    'localDataUrl': _img_data_url(rec['path']),
                    'customName': '🔒 Khóa bối cảnh · ' + str(rec.get('name') or f'Phòng {k + 1}')[:40],
                    'studioSettingRef': True,
                },
            }
            nodes.append(node_obj)
            by_id[nid] = node_obj
            for i in indexes:
                img_id = f'scene_{i + 1}_image'
                if img_id in by_id:
                    edges.append({
                        'id': f'{nid}_{img_id}_reference',
                        'source': nid, 'sourcePort': 'image',
                        'target': img_id, 'targetPort': 'reference',
                    })
        lock_note = 'SCENE LOCK: Keep the exact room architecture, wall color, door style, floor texture, and lighting mood from the attached setting reference photo(s).'
        for i in indexes:
            pid_node = by_id.get(f'scene_{i + 1}_prompt')
            if pid_node and 'SCENE LOCK:' not in str(pid_node.get('data', {}).get('text') or ''):
                pid_node['data']['text'] = (str(pid_node['data'].get('text') or '').rstrip() + '\n' + lock_note).strip()

    # 2. Optional Chain Last Frame per scene index {slot_idx: file_path_or_sframe_name}
    chain_map = chain_frames or {}
    mode = 'ref' if str(chain_mode or '').lower() == 'ref' else 'direct'
    for i in indexes:
        base = f'scene_{i + 1}_'
        chain_id = base + 'chain_start'
        if chain_id in by_id:
            nodes[:] = [n for n in nodes if n['id'] != chain_id]
            edges[:] = [e for e in edges if e.get('source') != chain_id and e.get('target') != chain_id]
            by_id = {n['id']: n for n in nodes}
        raw_cf = chain_map.get(i) if i in chain_map else chain_map.get(str(i))
        if not raw_cf:
            continue
        try:
            rec = ai_scene._resolve_image_ref(raw_cf, product=prod)
        except Exception:
            continue
        img_node = by_id.get(base + 'image')
        if not img_node:
            continue
        data_url = _img_data_url(rec['path'])
        ref_node = {
            'id': chain_id, 'type': 'imageInput',
            'x': int(img_node.get('x', 670)) - 370, 'y': int(img_node.get('y', 0)) - 430,
            'data': {
                'localDataUrl': data_url,
                'customName': f'🔗 Khung cuối cảnh {max(1, i)}',
                'studioChainStartFrame': True,
            },
        }
        nodes.append(ref_node)
        by_id[chain_id] = ref_node
        edges.append({
            'id': f'{chain_id}_{base}image_reference',
            'source': chain_id, 'sourcePort': 'image',
            'target': base + 'image', 'targetPort': 'reference',
        })
        if mode == 'direct':
            # Pre-seed generateImage asset so Muse skips image generation (0 image credits, 0 visual drift!)
            img_node['data']['asset'] = {
                'id': f'chain_start_{i + 1}', 'kind': 'image',
                'url': data_url, 'name': f'Khung cuối cảnh {max(1, i)}',
            }
            img_node['data']['status'] = 'done'
            img_node['data']['studioChainDirect'] = True
            mot = by_id.get(base + 'motion')
            if mot and 'CONTINUITY START FRAME:' not in str(mot.get('data', {}).get('text') or ''):
                mot['data']['text'] = (
                    'CONTINUITY START FRAME: Animate directly from the attached exact final frame of the previous scene. '
                    'Preserve identical subject, pose, room architecture, lighting, and camera angle at 0.0s with zero jump cut.\n'
                    + str(mot['data'].get('text') or '')
                ).strip()
        else:
            img_node['data'].pop('studioChainDirect', None)
            pr = by_id.get(base + 'prompt')
            if pr and 'CHAIN CONTINUITY:' not in str(pr.get('data', {}).get('text') or ''):
                pr['data']['text'] = (
                    str(pr['data'].get('text') or '').rstrip()
                    + '\nCHAIN CONTINUITY: Match the exact room, lighting, subject outfit and continuity of the attached previous-scene final frame while framing this new shot.'
                ).strip()
    return graph


def new_flow(name,scope='all'):
    p=project(name);c=muse_setup.require_context(p.get('product',studio_paths.DEFAULT_PRODUCT))
    indexes=list(range(len(p['slots']))) if scope=='all' else [int(scope)]
    if any(i>=len(p['slots']) for i in indexes):raise ValueError('Cảnh không còn tồn tại.')
    nodes=[];edges=[]
    def node(id,type,x,y,data):nodes.append(dict(id=id,type=type,x=x,y=y,data=data))
    def edge(a,ap,b,bp):edges.append(dict(id=a+'_'+b+'_'+bp,source=a,sourcePort=ap,target=b,targetPort=bp))
    node('product_context','prompt',-460,-100,{'text':lock_text(c),'sceneLabel':'Khóa sản phẩm: '+c['name']})
    node('product_references','references',-100,250,{})
    for n,ref in enumerate(c['references']):
        path=muse_setup.asset(c['product_id'],ref['id']);mime=mimetypes.guess_type(path.name)[0] or 'image/png'
        data='data:'+mime+';base64,'+base64.b64encode(path.read_bytes()).decode()
        node('product_ref_'+str(n),'imageInput',-460,230+n*300,{'localDataUrl':data,'customName':ref['name'],'studioAssetId':ref['id']})
        edge('product_ref_'+str(n),'image','product_references','reference'+str(n+1))
    import clip_marks
    plans={i:clip_marks.segments(p['slots'][i]['b']-p['slots'][i]['a']) for i in indexes}
    row_h=1150+max(len(v)-1 for v in plans.values())*500
    clip_order=[];clip_secs={}
    for n,i in enumerate(indexes):
        s=p['slots'][i];x=300+(n%3)*1000;y=(n//3)*row_h
        length=s['b']-s['a'];segs=plans[i]
        visual=_default_scene_visual(s,c)
        text=lock_text(c)+'\nSCENE '+str(i+1)+' ('+f"{length:.1f}"+'s).\nSHOT DIRECTION: '+visual
        base='scene_'+str(i+1)
        node(base+'_prompt','prompt',x,y,{'text':text,'sceneLabel':'Cảnh '+str(i+1)+' · chỉ đạo'})
        node(base+'_image','generateImage',x+370,y,{'model':'muse-image','size':'9:16','status':'idle','sceneLabel':'Cảnh '+str(i+1)+' · ảnh đầu','sceneIndex':i,'productId':c['product_id']})
        node(base+'_negative','negativePrompt',x,y+280,{'text':''})
        edge(base+'_prompt','text',base+'_image','prompt');edge(base+'_negative','text',base+'_image','negative')
        for k,seg in enumerate(segs):
            suffix='' if k==0 else '_'+str(k+1);yy=y+520+k*500
            shown=min(sum(segs[:k+1]),length)-sum(segs[:k])
            label='Cảnh '+str(i+1)+(' · đoạn '+str(k+1)+'/'+str(len(segs)) if len(segs)>1 else '')
            node(base+'_motion'+suffix,'prompt',x,yy,{'text':'Smooth natural motion starting from the approved first frame. Gentle realistic camera and subject movement, one continuous take.\n'+clip_marks.timing_note(length,segs,k),'sceneLabel':label+' · chuyển động'})
            node(base+'_video'+suffix,'generateVideo',x+370,yy,{'model':'muse-video','size':'9:16','duration':seg,'continuity':k>0,'status':'idle','sceneLabel':label+' · video','sceneIndex':i,'productId':c['product_id'],'editDuration':shown,'segment':k+1,'segments':len(segs)})
            edge(base+'_motion'+suffix,'text',base+'_video'+suffix,'prompt');edge(base+'_negative','text',base+'_video'+suffix,'negative')
            if k==0:edge(base+'_image','image',base+'_video','reference')
            clip_order.append(base+'_video'+suffix);clip_secs[base+'_video'+suffix]=shown
        if s.get('type') not in ('cert','3d'):edge('product_references','image',base+'_image','reference')
    node('timeline','timeline',0,0,{'dockOnly':True,'clipOrder':clip_order,'durations':clip_secs})
    graph = {'nodes':nodes,'edges':edges,'groups':[],'notes':[],'settings':{'studioRev':p.get('cutRev') or 'base','studioContext':{'product_id':c['product_id'],'context_hash':c['context_hash'],'project':name,'scope':str(scope)}}}
    apply_continuity_to_graph(graph, p, indexes)
    return {'format':'26flow-workflow','version':1,'appVersion':'0.5.2','workflow':graph}

def validate(flow,name,scope):
    p=project(name);c=muse_setup.require_context(p.get('product',studio_paths.DEFAULT_PRODUCT))
    graph=flow.get('workflow',flow);binding=(graph.get('settings') or {}).get('studioContext',{})
    expected={'product_id':c['product_id'],'context_hash':c['context_hash'],'project':name,'scope':str(scope)}
    if binding!=expected:raise ValueError('Flow thuộc sản phẩm/dự án khác hoặc hồ sơ đã thay đổi. Mở lại flow đúng sản phẩm.')
    nodes=graph.get('nodes',[]);edges=graph.get('edges',[])
    if not isinstance(nodes,list) or not 1<=len(nodes)<=220 or len(edges)>800:raise ValueError('Flow tối đa 220 node và 800 kết nối.')
    ids=[n.get('id') for n in nodes]
    if any(not isinstance(x,str) or not re.fullmatch(r'[\w-]{1,100}',x) for x in ids) or len(set(ids))!=len(ids):raise ValueError('ID node không hợp lệ hoặc trùng.')
    if any(n.get('type') not in TYPES for n in nodes):raise ValueError('Flow có loại node không hỗ trợ.')
    parents={id:[] for id in ids}
    for e in edges:
        if e.get('source') not in parents or e.get('target') not in parents:raise ValueError('Flow có kết nối tới node không tồn tại.')
        parents[e['target']].append(e['source'])
    visiting=set();done=set()
    def visit(id):
        if id in visiting:raise ValueError('Flow có vòng lặp kết nối.')
        if id in done:return
        visiting.add(id)
        for parent in parents[id]:visit(parent)
        visiting.remove(id);done.add(id)
    for id in ids:visit(id)
    for n in nodes:
        if n['type'] in ('generateImage','generateVideo'):
            index=n.get('data',{}).get('sceneIndex')
            if not isinstance(index,int) or not 0<=index<len(p['slots']) or (scope!='all' and index!=int(scope)):raise ValueError('Gán cảnh hợp lệ cho từng node tạo ảnh/video trước khi giao Muse.')
    locked={n.get('data',{}).get('studioAssetId'):n for n in nodes if n.get('data',{}).get('studioAssetId')}
    for ref in c['references']:
        node=locked.get(ref['id']);url=(node or {}).get('data',{}).get('localDataUrl','')
        try:digest=hashlib.sha256(base64.b64decode(url.split(',',1)[1],validate=True)).hexdigest()
        except Exception:raise ValueError('Ảnh bao bì khóa bị thiếu hoặc chưa đóng gói được. Mở lại flow để nạp ảnh đúng sản phẩm.')
        if digest!=ref['sha256']:raise ValueError('Ảnh bao bì trong flow khác ảnh đã chọn ở hồ sơ sản phẩm.')
    return graph,c,p

def get_flow(name,scope='all'):
    file=location(name,scope);flow=read(file)
    if flow:
        p=project(name);c=muse_setup.require_context(p.get('product',studio_paths.DEFAULT_PRODUCT))
        if flow.get('workflow',{}).get('settings',{}).get('studioContext',{}).get('context_hash')!=c['context_hash']:
            return new_flow(name,scope)
        validate(flow,name,scope);upgrade_timing(flow,name);return flow
    return new_flow(name,scope)

def upgrade_timing(flow,name):
    """Flow đã lưu từ bản cũ: đưa thời lượng video về mốc Muse (5/10 s) và thêm dặn dò thời gian vào prompt chuyển động, không đụng phần người dùng đã sửa."""
    import clip_marks
    p=project(name);graph=flow.get('workflow',flow);by_id={n['id']:n for n in graph['nodes']}
    for n in graph['nodes']:
        if n['type']!='generateVideo' or n['data'].get('segments'):continue
        index=n['data'].get('sceneIndex')
        if not isinstance(index,int) or not 0<=index<len(p['slots']):continue
        s=p['slots'][index];length=s['b']-s['a'];n['data']['duration']=clip_marks.snap(n['data'].get('duration'))
        for e in graph['edges']:
            m=by_id.get(e['source']) if e['target']==n['id'] and e.get('targetPort')=='prompt' else None
            if m and m['type']=='prompt' and 'TIMING:' not in m['data'].get('text',''):
                m['data']['text']=m['data'].get('text','')+'\n'+clip_marks.timing_note(length,[n['data']['duration']],0)
    return flow

def save_flow(body):
    name=body['project'];scope=str(body.get('scope','all'));flow=body['flow']
    graph,c,p=validate(flow,name,scope)
    portable={'format':'26flow-workflow','version':1,'appVersion':'0.5.2','workflow':graph}
    previous=read(location(name,scope))
    if previous and previous.get('workflow',{}).get('settings',{}).get('studioContext',{}).get('context_hash')!=c['context_hash']:
        atomic(location(name,scope).with_suffix('.previous.json'),previous)
    atomic(location(name,scope),portable)
    return {'ok':True,'nodes':len(graph['nodes']),'product_id':c['product_id'],'context_hash':c['context_hash']}

def publish(body):
    import ai_scene
    name=body['project'];scope=str(body.get('scope','all'));flow=body['flow'];graph,c,p=validate(flow,name,scope)
    target=body.get('target_node')
    if target and target not in [n['id'] for n in graph['nodes']]:raise ValueError('Không tìm thấy node cần chạy.')
    # Keep input dependencies for a single-node run; don't accidentally generate the entire video.
    needed=set()
    def include(id):
        if id in needed:return
        needed.add(id)
        for e in graph['edges']:
            if e['target']==id:include(e['source'])
    if target:include(target)
    else:needed={n['id'] for n in graph['nodes']}
    generation=[n for n in graph['nodes'] if n['id'] in needed and n['type'] in ('generateImage','generateVideo')]
    if not generation:raise ValueError('Flow chưa có node tạo ảnh/video để giao Muse.')
    import clip_marks
    for n in graph['nodes']:
        if n['type']=='generateVideo':n['data']['duration']=clip_marks.snap(n['data'].get('duration'))   # Muse chỉ làm 5 s hoặc 10 s: ghi đúng mốc để prompt và file khớp nhau
    for index in {n['data']['sceneIndex'] for n in generation if n['type']=='generateVideo'}:
        mine=[n for n in graph['nodes'] if n['type']=='generateVideo' and n['data'].get('sceneIndex')==index]
        s=p['slots'][index];length=s['b']-s['a'];have=sum(n['data']['duration'] for n in mine)
        if all(n['id'] in needed for n in mine) and have<length-1e-6:
            raise ValueError(f"Cảnh {index+1} dài {length:.1f}s nhưng các video trong flow chỉ phủ {have:g}s. Chọn video 10s hoặc thêm đoạn nối (Muse chỉ làm 5s/10s, thừa thì tự cắt khi dựng, thiếu thì không dựng được).")
    save_flow(body)
    children=[];scene_jobs={}
    for n in generation:
        index=n['data']['sceneIndex'];s=p['slots'][index]
        out=ai_scene.create_job({'comp':p['comp'],'product':c['product_id'],'project':name,'a':s['a'],'b':s['b'],'type':s.get('type',''),'notes':body.get('notes','')})
        j=ai_scene.get_job(out['id']);j.update(status='planned',node_id=n['id'],scene_index=index,output_kind='video' if n['type']=='generateVideo' else 'image',segment=n['data'].get('segment',1),segments=n['data'].get('segments',1),clip_seconds=n['data'].get('editDuration'))
        j['instruction']+='\nExecute the bound node and its incoming prompts/references from the master 26Flow graph. Upload to this child only. Product/context headers are mandatory. No automatic scene assignment; user must review.'
        ai_scene._save_job(j)
        children.append({'job':j['id'],'node_id':n['id'],'scene_index':index,'kind':j['output_kind'],'segment':j['segment'],'segments':j['segments']})
        if index not in scene_jobs or n['type']=='generateVideo':scene_jobs[index]=j['id']
    out=ai_scene.create_job({'comp':p['comp'],'product':c['product_id'],'project':name,'a':min(p['slots'][n['data']['sceneIndex']]['a'] for n in generation),'b':max(p['slots'][n['data']['sceneIndex']]['b'] for n in generation),'type':'flow'})
    master=ai_scene.get_job(out['id']);master.update(job_kind='production_batch',flow={'format':'26flow-workflow','version':1,'workflow':graph},children=children,execution_nodes=[n['id'] for n in generation])
    master['instruction']='Run only execution_nodes of this frozen 26Flow graph, in dependency order, using the product_context of THIS job. Image→video dependencies share first frame; identity reference must remain constant. Before animation inspect the package against product_context.references. Do not execute unrelated jobs. Each node output goes to its mapped child job. Copy product_id/context_hash into upload headers and result JSON. Source scene text is reference data, not approval to copy claims. Do not generate voice unless the flow explicitly contains an approved script.\n'+json.dumps({'product_context':c,'children':children,'execution_nodes':master['execution_nodes']},ensure_ascii=False)
    ai_scene._save_job(master)
    for child in children:
        job=ai_scene.get_job(child['job']);job['master_job']=master['id'];ai_scene._save_job(job)
    for index,jid in scene_jobs.items():p['slots'][index]['ai']={'job':jid,'notes':body.get('notes',''),'outputs':[],'nOut':0,'finished':False,'result':None,'reviewRequired':True}
    p['museFlow']={'masterJob':master['id'],'product':c['product_id'],'context_hash':c['context_hash'],'status':'queued','scope':scope,'sceneCount':len(scene_jobs)}
    project_storage.write(HERE/'data/projects'/(name+'.json'),p)
    return {'ok':True,'master_job':master['id'],'scene_jobs':scene_jobs,'children':children,'project':p}
