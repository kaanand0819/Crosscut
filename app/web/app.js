const $ = id => document.getElementById(id);
let currentStatus=null, streamSession=null, polling=false, busy=false;
let circle=null, editing=false, dragging=false, saving=false, frameSize=[960,540];
let previousSession=null, previousCount=null, feedbackTimer;
let historyOffset=0, historyBusy=false, historyRequest=0;
let keyboardSave;
let uiMode=null,videoInfo=null,videoLoading=false,line=null,lineDrag=null,videoInfoLoading=null;
const defaultLine={start:[.5,.12],end:[.5,.88],in_side:-1,hysteresis:.018,min_track_frames:3,max_gap_frames:30,cooldown_seconds:.35};
const pageSize=30;

async function request(path, options={}) {
  const response=await fetch(path,options);
  if(!response.ok){let body;try{body=await response.json()}catch{};throw new Error(typeof body?.detail==='string'?body.detail:`Request failed (${response.status}). Please try again.`)}
  return response.json();
}
function showError(message){$('error').textContent=message;$('error').hidden=false}
function countFeedback(delta){
  clearTimeout(feedbackTimer);
  $('increment').textContent='+'+delta;
  $('entryToast').textContent=delta===1?'＋1 · Person counted':`＋${delta} · People counted`;
  const targets=[[$('increment'),'animate'],[$('entryToast'),'animate'],[document.querySelector('.counter'),'pop'],[$('preview'),'flash'],[$('circleFlash'),'flash'],[$('lineFlash'),'flash']];
  targets.forEach(([el,cls])=>el.classList.remove(cls));
  void $('preview').offsetWidth;
  targets.forEach(([el,cls])=>el.classList.add(cls));
  feedbackTimer=setTimeout(()=>targets.forEach(([el,cls])=>el.classList.remove(cls)),2100);
}
function drawCircle(){
  if(!circle)return;
  const [w,h]=frameSize,r=circle.radius*Math.min(w,h),[x,y]=circle.center;
  $('circleEditor').setAttribute('viewBox',`0 0 ${w} ${h}`);
  $('circleFlash').setAttribute('viewBox',`0 0 ${w} ${h}`);
  $('flashCircle').setAttribute('cx',x*w);$('flashCircle').setAttribute('cy',y*h);$('flashCircle').setAttribute('r',r);
  $('editableCircle').setAttribute('cx',x*w);$('editableCircle').setAttribute('cy',y*h);$('editableCircle').setAttribute('r',r);
  $('circleHandle').setAttribute('cx',x*w);$('circleHandle').setAttribute('cy',y*h);
  $('radius').value=Math.round(circle.radius*100);$('radiusValue').textContent=Math.round(circle.radius*100)+'%';
}
function render(s){
  currentStatus=s;
  if(uiMode===null)uiMode=s.video_id||!['starting','running'].includes(s.state)?'video':'camera';
  if(s.video_id&&!videoInfo&&videoInfoLoading!==s.video_id){
    videoInfoLoading=s.video_id;
    request('/api/videos/'+s.video_id).then(info=>{if(currentStatus.video_id===info.id){videoInfo=info;line=structuredClone(s.line);render(currentStatus)}}).catch(e=>showError(e.message)).finally(()=>videoInfoLoading=null);
  }
  const active=['starting','running','stopping'].includes(s.state),transitioning=['starting','stopping'].includes(s.state);
  const count=Object.values(s.session_counts).reduce((a,b)=>a+b,0);
  if(previousSession===s.session_id&&previousCount!==null&&count>previousCount)countFeedback(count-previousCount);
  if(previousSession!==s.session_id){
    clearTimeout(feedbackTimer);
    $('increment').classList.remove('animate');$('entryToast').classList.remove('animate');
    document.querySelector('.counter').classList.remove('pop');$('preview').classList.remove('flash');$('circleFlash').classList.remove('flash');$('lineFlash').classList.remove('flash');
  }
  previousSession=s.session_id;previousCount=count;
  $('count').textContent=count.toLocaleString();
  $('status').textContent={idle:'Camera off',starting:'Opening camera…',running:'Counting entries',stopping:'Closing camera…',stopped:'Camera off',finished:'Video finished',error:'Camera unavailable'}[s.state]||'Camera off';
  $('startStop').textContent=s.state==='starting'?'Starting…':s.state==='stopping'?'Stopping…':active?'Stop':'Start';
  $('startStop').disabled=busy||transitioning||saving;
  $('startStop').classList.toggle('running',active);
  $('adjustCircle').disabled=transitioning||saving;
  $('radius').disabled=saving;
  $('demoNotice').hidden=!s.synthetic;
  $('liveBadge').hidden=s.state!=='running'||!s.frame;
  $('previewTitle').textContent=s.state==='error'?'The camera couldn’t open.':s.state==='starting'?'Opening your camera…':'Your camera is ready to start.';
  $('previewHint').textContent=s.state==='error'?'Check camera access, then press Start to try again.':s.state==='starting'?'Counting will begin automatically.':'Press Start to open it and start counting.';
  if(s.error)showError(s.error);
  if(s.frame_size){frameSize=uiMode==='video'&&videoInfo?[videoInfo.width,videoInfo.height]:s.frame_size;$('preview').style.aspectRatio=frameSize[0]+'/'+frameSize[1]}
  if(!editing&&!saving){circle=structuredClone(s.circle);drawCircle()}
  if(uiMode==='camera'){
    if(active&&s.frame){$('placeholder').hidden=true;$('feed').hidden=false;if(streamSession!==s.session_id){$('feed').src='/api/stream?t='+Date.now();streamSession=s.session_id}}
    else{$('feed').hidden=true;$('feed').removeAttribute('src');$('placeholder').hidden=false;streamSession=null}
  }
  renderVideo(s,active);
  window.studio?.render(s,active);
}
async function poll(){
  if(polling||busy)return;polling=true;
  try{render(await request('/api/status'))}
  catch(e){$('status').textContent='Connection lost';$('liveBadge').hidden=true;$('feed').hidden=true;$('feed').removeAttribute('src');$('placeholder').hidden=false;streamSession=null;$('startStop').disabled=true;$('adjustCircle').disabled=true;showError(e.message)}
  finally{polling=false}
}
$('startStop').addEventListener('click',async()=>{
  if(busy||!currentStatus)return;
  const active=['starting','running','stopping'].includes(currentStatus.state);
  busy=true;$('startStop').disabled=true;$('startStop').textContent=active?'Stopping…':'Starting…';$('error').hidden=true;
  try{
    if(uiMode==='video'&&!active){
      if(!videoInfo)throw new Error('Choose a video first.');
      if(Math.hypot(line.end[0]-line.start[0],line.end[1]-line.start[1])<.05)throw new Error('Make the counting line a little longer.');
      render(await request('/api/videos/'+videoInfo.id+'/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({line})}));
    }
    render(await request(active?'/api/stop':'/api/start',{method:'POST'}));
  }catch(e){showError(e.message)}finally{busy=false;if(currentStatus)render(currentStatus)}
});
async function saveCircle(){
  if(saving||!circle)return;
  saving=true;if(currentStatus)render(currentStatus);
  try{circle=await request('/api/circle',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(circle)});$('error').hidden=true}
  catch(e){showError(e.message);circle=structuredClone(currentStatus.circle);drawCircle()}
  finally{saving=false;await poll()}
}
$('adjustCircle').addEventListener('click',()=>{
  editing=!editing;$('circleEditor').toggleAttribute('hidden',!editing);$('circleTools').hidden=!editing;$('adjustCircle').textContent=editing?'Done':'Adjust circle';drawCircle();
});
const overlay=$('circleEditor');
function moveCircle(event){
  const rect=overlay.getBoundingClientRect(),[w,h]=frameSize,r=circle.radius*Math.min(w,h);
  circle.center=[Math.max(r/w,Math.min(1-r/w,(event.clientX-rect.left)/rect.width)),Math.max(r/h,Math.min(1-r/h,(event.clientY-rect.top)/rect.height))];drawCircle();
}
overlay.addEventListener('pointerdown',e=>{if(!editing||saving)return;dragging=true;overlay.setPointerCapture(e.pointerId);moveCircle(e)});
overlay.addEventListener('pointermove',e=>{if(dragging)moveCircle(e)});
overlay.addEventListener('pointerup',async e=>{if(!dragging)return;dragging=false;overlay.releasePointerCapture(e.pointerId);await saveCircle()});
overlay.addEventListener('pointercancel',()=>{dragging=false;circle=structuredClone(currentStatus.circle);drawCircle()});
overlay.addEventListener('keydown',event=>{
  if(!editing||saving||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;
  event.preventDefault();const [w,h]=frameSize,r=circle.radius*Math.min(w,h),step=event.shiftKey ? 0.03 : 0.01;
  circle.center=[Math.max(r/w,Math.min(1-r/w,circle.center[0]+(event.key==='ArrowRight'?step:event.key==='ArrowLeft'?-step:0))),Math.max(r/h,Math.min(1-r/h,circle.center[1]+(event.key==='ArrowDown'?step:event.key==='ArrowUp'?-step:0)))];
  drawCircle();clearTimeout(keyboardSave);keyboardSave=setTimeout(saveCircle,250);
});
$('radius').addEventListener('input',()=>{if(saving)return;circle.radius=Number($('radius').value)/100;const[w,h]=frameSize,r=circle.radius*Math.min(w,h);circle.center=[Math.max(r/w,Math.min(1-r/w,circle.center[0])),Math.max(r/h,Math.min(1-r/h,circle.center[1]))];drawCircle()});
$('radius').addEventListener('change',saveCircle);

function historyMessage(text){$('historyEvents').replaceChildren();const p=document.createElement('p');p.className='history-empty';p.textContent=text;$('historyEvents').append(p)}
function dateLabel(value){return new Date(value).toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})}
function appendEvent(e){
  const card=document.createElement('article');card.className='history-event';
  if(e.snapshot_path){const img=document.createElement('img');img.src='/api/snapshots/'+encodeURIComponent(e.snapshot_path);img.alt=`Saved snapshot of Person #${e.track_id}`;img.loading='lazy';img.addEventListener('error',()=>{const fallback=document.createElement('div');fallback.className='no-snapshot';fallback.textContent='Snapshot unavailable';img.replaceWith(fallback)},{once:true});card.append(img)}
  else{const p=document.createElement('div');p.className='no-snapshot';p.textContent='No snapshot saved';card.append(p)}
  const info=document.createElement('div');info.className='event-info';const title=document.createElement('strong');title.textContent=e.counting_mode==='circle'?'Circle entry':e.camera_id?.startsWith('video-')?'Video crossing':e.direction==='in'?'Earlier line crossing · in':'Earlier line crossing · out';const detail=document.createElement('p');detail.textContent=`${dateLabel(e.timestamp)} · Person #${e.track_id}${e.synthetic?' · demo':''}${e.camera_id?.startsWith('video-')?' · '+formatTime(e.source_seconds)+' in video':''}`;info.append(title,detail);card.append(info);$('historyEvents').append(card);
}
async function loadHistory(reset=true){
  if(!reset&&historyBusy)return;
  const token=++historyRequest;historyBusy=true;$('loadMore').hidden=true;
  if(reset){historyOffset=0;historyMessage('Loading history…')}
  const offset=historyOffset,session=$('sessionFilter').value;
  $('historyExport').href='/api/export'+(session?'?session_id='+encodeURIComponent(session):'');
  try{
    const events=await request('/api/events?limit='+pageSize+'&offset='+offset+(session?'&session_id='+encodeURIComponent(session):''));
    if(token!==historyRequest)return;
    if(reset)$('historyEvents').replaceChildren();
    events.forEach(appendEvent);historyOffset=offset+events.length;
    if(!historyOffset)historyMessage('No counts in this session yet. Saved entries and snapshots will appear here.');
    $('loadMore').hidden=events.length<pageSize;
  }catch(e){if(token===historyRequest)historyMessage(e.message)}finally{if(token===historyRequest)historyBusy=false}
}
$('historyButton').addEventListener('click',async()=>{
  const opening=++historyRequest;
  $('historyDialog').showModal();$('sessionFilter').replaceChildren(new Option('All recent sessions',''));
  $('historyNote').textContent='Loading saved sessions…';historyMessage('Loading history…');
  try{const sessions=await request('/api/sessions');if(opening!==historyRequest||!$('historyDialog').open)return;sessions.forEach(s=>$('sessionFilter').append(new Option(`${dateLabel(s.started_at)} · ${s.count} count${s.count===1?'':'s'}${s.video_name?' · '+s.video_name:s.counting_mode==='line'?' · line mode':''}`,s.session_id)));$('historyNote').textContent=`${currentStatus?.synthetic?'Demo history. ':''}Showing retained records. Earlier line counts are labeled separately.`;await loadHistory()}
  catch(e){historyMessage(e.message);$('historyNote').textContent=''}
});
$('closeHistory').addEventListener('click',()=>$('historyDialog').close());
$('historyDialog').addEventListener('close',()=>{historyRequest++;historyBusy=false});
$('sessionFilter').addEventListener('change',()=>loadHistory());
$('loadMore').addEventListener('click',()=>loadHistory(false));
function formatTime(value){const seconds=Math.max(0,Math.floor(value||0));return Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')}
function drawLine(){
  if(!line)return;
  const[w,h]=frameSize;
  ['lineEditor','lineFlash'].forEach(id=>$(id).setAttribute('viewBox',`0 0 ${w} ${h}`));
  ['editableLine','flashLine'].forEach(id=>{const el=$(id);el.setAttribute('x1',line.start[0]*w);el.setAttribute('y1',line.start[1]*h);el.setAttribute('x2',line.end[0]*w);el.setAttribute('y2',line.end[1]*h)});
  ['start','end'].forEach((key,i)=>{const el=$(i?'lineB':'lineA');el.setAttribute('cx',line[key][0]*w);el.setAttribute('cy',line[key][1]*h)});
}
function renderVideo(s,active){
  const video=uiMode==='video',chosen=video&&videoInfo,selected=chosen&&s.video_id===videoInfo.id;
  $('cameraMode').classList.toggle('selected',!video);$('cameraMode').setAttribute('aria-pressed',String(!video));
  $('videoMode').classList.toggle('selected',video);$('videoMode').setAttribute('aria-pressed',String(video));
  $('cameraMode').disabled=active||busy||videoLoading;$('videoMode').disabled=active||busy||videoLoading;
  $('videoFile').disabled=active||busy||videoLoading;
  $('trySample').disabled=active||busy||videoLoading||sampleFetching;
  document.querySelector('.upload-button').classList.toggle('disabled',active||busy||videoLoading);
  $('videoPanel').hidden=!video;$('adjustCircle').hidden=video;$('circleTools').hidden=video||!editing;
  $('circleEditor').toggleAttribute('hidden',video||!editing);$('circleFlash').toggleAttribute('hidden',video);
  $('lineEditor').toggleAttribute('hidden',!chosen||active||videoLoading);$('lineFlash').toggleAttribute('hidden',!video);
  $('lineHelp').hidden=!chosen||active;
  $('countHint').textContent=video?'Every crossing. Both directions.':'One entry when a person enters the circle.';
  $('countExplanation').textContent=video?'Every crossing counts. Going back across counts again.':'Staying inside counts once. Leaving and coming back counts again.';
  $('liveBadge').hidden=video||s.state!=='running'||!s.frame;
  $('videoProgress').hidden=!chosen||!selected||s.state==='idle';
  $('videoExport').hidden=!selected||!s.session_id||!['finished','stopped'].includes(s.state);
  if(s.session_id)$('videoExport').href='/api/export?session_id='+encodeURIComponent(s.session_id);
  $('feed').alt=video?'Video preview with person boxes and a counting line':'Live camera with person boxes and a counting circle';
  if(!video)return;
  $('videoName').textContent=videoLoading?'Uploading video…':videoInfo?.name||'Choose a video of people';
  $('videoHelp').textContent=videoInfo?`${formatTime(videoInfo.duration_seconds)} · Position the line, then count crossings.`:'Upload → position the counting line → Count video';
  if(!selected)$('count').textContent='0';
  $('startStop').disabled=busy||videoLoading||['starting','stopping'].includes(s.state)||!chosen;
  $('startStop').textContent=s.state==='stopping'?'Stopping…':active?s.state==='starting'?'Preparing…':'Stop':selected&&['finished','stopped'].includes(s.state)?'Count again':'Count video';
  $('status').textContent=videoLoading?'Uploading…':active?s.state==='starting'?'Loading detector…':'Counting video…':selected&&s.state==='finished'?'Complete':selected&&s.state==='stopped'?'Stopped · partial result':chosen?'Ready to count':'No video selected';
  if(selected&&s.state==='error')$('status').textContent='Video could not be processed';
  $('previewTitle').textContent='Count crossings in a video.';$('previewHint').textContent='Choose a video, then position the counting line.';
  if(chosen){
    $('placeholder').hidden=true;$('feed').hidden=false;
    if(selected&&s.frame&&['running','stopping','finished','stopped'].includes(s.state)){
      if(streamSession!==s.session_id){$('feed').src='/api/stream?t='+Date.now();streamSession=s.session_id}
    }else{if($('feed').getAttribute('src')!==videoInfo.preview_url)$('feed').src=videoInfo.preview_url;streamSession=null}
    drawLine();
  }else{$('feed').hidden=true;$('placeholder').hidden=false}
  const percentage=s.state==='finished'?100:s.progress===null?null:Math.round(s.progress*100);
  if(percentage===null)$('processingProgress').removeAttribute('value');else $('processingProgress').value=percentage;
  $('progressLabel').textContent=s.state==='finished'?`Complete · ${Object.values(s.session_counts).reduce((a,b)=>a+b,0)} crossings`:(percentage===null?'Processing':percentage+'%')+' · '+formatTime(s.source_seconds)+' / '+formatTime(s.duration_seconds);
}
$('videoMode').addEventListener('click',()=>{uiMode='video';editing=false;render(currentStatus)});
$('cameraMode').addEventListener('click',async()=>{if(busy)return;busy=true;try{const status=await request('/api/camera',{method:'POST'});uiMode='camera';render(status);$('error').hidden=true}catch(e){showError(e.message)}finally{busy=false;if(currentStatus)render(currentStatus)}});
document.querySelector('.upload-button').addEventListener('keydown',event=>{if(['Enter',' '].includes(event.key)&&!$('videoFile').disabled){event.preventDefault();$('videoFile').click()}});
async function loadVideo(file, sample=false){
  if(videoLoading||busy||!currentStatus||['starting','running','stopping'].includes(currentStatus.state))return;
  if(file.size>1024*1024*1024){showError('Choose a video smaller than 1 GB.');return}
  videoLoading=true;$('error').hidden=true;render(currentStatus);
  try{
    const info=await request('/api/videos',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)},body:file});
    videoInfo=info;line=structuredClone(defaultLine);
    if(sample){line.start=[.5,.45];line.end=[.5,1]}
    uiMode='video';
    render(await request('/api/videos/'+info.id+'/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({line})}));
  }catch(e){showError(e.message)}finally{videoLoading=false;$('videoFile').value='';render(currentStatus)}
}
$('videoFile').addEventListener('change',async()=>{
  const file=$('videoFile').files[0];if(file)await loadVideo(file);
});
let sampleFetching=false;
async function loadSample(){
  if(sampleFetching||videoLoading||busy||!currentStatus||['starting','running','stopping'].includes(currentStatus.state))return;
  sampleFetching=true;$('trySample').disabled=true;$('trySample').textContent='Loading sample…';
  try{
    const response=await fetch('/assets/sample.mp4');
    if(!response.ok)throw new Error('The sample video could not load. Please try again.');
    await loadVideo(new File([await response.blob()],'Airport sample.mp4',{type:'video/mp4'}),true);
  }catch(e){showError(e.message)}finally{sampleFetching=false;$('trySample').textContent='Try sample video ↗';if(currentStatus)render(currentStatus)}
}
$('trySample').addEventListener('click',loadSample);
$('demoSample').addEventListener('click',()=>{$('demoDialog').close();loadSample()});
const lineOverlay=$('lineEditor');
function linePoint(event){const r=lineOverlay.getBoundingClientRect();return[Math.max(0,Math.min(1,(event.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(event.clientY-r.top)/r.height))]}
lineOverlay.addEventListener('pointerdown',event=>{
  if(!line||busy)return;
  const p=linePoint(event),r=lineOverlay.getBoundingClientRect(),distance=(a,b)=>Math.hypot((a[0]-b[0])*r.width,(a[1]-b[1])*r.height);
  const a=line.start,b=line.end,dx=(b[0]-a[0])*r.width,dy=(b[1]-a[1])*r.height;
  const t=Math.max(0,Math.min(1,(((p[0]-a[0])*r.width)*dx+((p[1]-a[1])*r.height)*dy)/(dx*dx+dy*dy)));
  const near=[a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])];
  const kind=distance(p,a)<24?'start':distance(p,b)<24?'end':distance(p,near)<18?'move':'draw';
  lineDrag={kind,origin:p,original:structuredClone(line)};
  if(kind==='draw'){line.start=p;line.end=[...p]}
  lineOverlay.setPointerCapture(event.pointerId);drawLine();
});
lineOverlay.addEventListener('pointermove',event=>{
  if(!lineDrag)return;const p=linePoint(event);
  if(lineDrag.kind==='move'){
    const original=lineDrag.original,dx=Math.max(-Math.min(original.start[0],original.end[0]),Math.min(1-Math.max(original.start[0],original.end[0]),p[0]-lineDrag.origin[0])),dy=Math.max(-Math.min(original.start[1],original.end[1]),Math.min(1-Math.max(original.start[1],original.end[1]),p[1]-lineDrag.origin[1]));
    line.start=[original.start[0]+dx,original.start[1]+dy];line.end=[original.end[0]+dx,original.end[1]+dy];
  }else line[lineDrag.kind==='start'?'start':'end']=p;
  drawLine();
});
lineOverlay.addEventListener('pointerup',event=>{if(!lineDrag)return;if(Math.hypot(line.end[0]-line.start[0],line.end[1]-line.start[1])<.05){line=lineDrag.original;showError('Drag farther to draw a counting line.')}lineDrag=null;lineOverlay.releasePointerCapture(event.pointerId);drawLine()});
lineOverlay.addEventListener('pointercancel',()=>{if(lineDrag)line=lineDrag.original;lineDrag=null;drawLine()});
lineOverlay.addEventListener('keydown',event=>{if(!line||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;event.preventDefault();const dx=event.key==='ArrowRight'?.01:event.key==='ArrowLeft'?-.01:0,dy=event.key==='ArrowDown'?.01:event.key==='ArrowUp'?-.01:0;if([...line.start,...line.end].every(Number.isFinite)&&[line.start,line.end].every(p=>p[0]+dx>=0&&p[0]+dx<=1&&p[1]+dy>=0&&p[1]+dy<=1)){line.start=[line.start[0]+dx,line.start[1]+dy];line.end=[line.end[0]+dx,line.end[1]+dy];drawLine()}});
poll();setInterval(poll,500);

/* Playback and vector notes share normalized coordinates with the count line. */
(() => {
  const player=$('player'),layer=$('annotationLayer'),svgNS='http://www.w3.org/2000/svg';
  let tool='line',ink='#7da5ff',marks=[],draft=null,loadedFor=null,loaded=false;
  let libraryLoaded=false;
  let saveQueue=Promise.resolve(),pending=0,saveMessage='NO CLIP LOADED',active=false,loadToken=0;
  const toolHelp={view:'Play or scrub to find the moment you want.',line:'Drag the line or its ends to choose where people count.',pen:'Pause anywhere, then draw directly over the video.',rectangle:'Drag a box around an area you want to highlight.',arrow:'Drag from the tail to the tip of your arrow.',text:'Enter a label below, then click to place it on the video.'};

  function shape(mark){
    const [w,h]=frameSize,points=mark.points.map(p=>[p[0]*w,p[1]*h]);
    const group=document.createElementNS(svgNS,'g');
    const style={stroke:mark.color,'stroke-width':'2.5',fill:'none','stroke-linecap':'round','stroke-linejoin':'round','vector-effect':'non-scaling-stroke'};
    function add(kind,attrs){const el=document.createElementNS(svgNS,kind);Object.entries({...style,...attrs}).forEach(([k,v])=>el.setAttribute(k,v));group.append(el);return el}
    const a=points[0],b=points[points.length-1];
    if(mark.kind==='pen')add('polyline',{points:points.map(p=>p.join(',')).join(' ')});
    if(mark.kind==='rectangle')add('rect',{x:Math.min(a[0],b[0]),y:Math.min(a[1],b[1]),width:Math.abs(a[0]-b[0]),height:Math.abs(a[1]-b[1])});
    if(mark.kind==='arrow'){
      add('line',{x1:a[0],y1:a[1],x2:b[0],y2:b[1]});
      const angle=Math.atan2(b[1]-a[1],b[0]-a[0]),size=Math.min(w,h)*.035;
      add('polyline',{points:`${b[0]-size*Math.cos(angle-.5)},${b[1]-size*Math.sin(angle-.5)} ${b.join(',')} ${b[0]-size*Math.cos(angle+.5)},${b[1]-size*Math.sin(angle+.5)}`});
    }
    if(mark.kind==='text'){
      const text=add('text',{x:a[0],y:a[1],fill:mark.color,stroke:'#14171d','font-size':Math.max(14,Math.min(w,h)*.035),'stroke-width':3});
      text.textContent=mark.text;
    }
    return group;
  }
  function renderMarks(){
    const [w,h]=frameSize;layer.setAttribute('viewBox',`0 0 ${w} ${h}`);
    const time=active?(currentStatus?.source_seconds||0):player.currentTime;
    const visible=marks.filter(m=>time>=m.start&&(m.end===null||time<=m.end));
    $('savedMarks').replaceChildren(...visible.map(shape));
    $('draftMark').replaceChildren(...(draft?[shape(draft)]:[]));
  }
  function setTool(value){
    tool=value;draft=null;$('draftMark').replaceChildren();
    if(value!=='view')player.pause();
    document.querySelectorAll('[data-tool]').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.tool===tool)));
    $('toolHelp').textContent=toolHelp[tool];
    if(currentStatus)render(currentStatus);
  }
  function save(){
    const id=loadedFor,document={version:1,marks:structuredClone(marks)};
    pending++;saveMessage='SAVING NOTES…';$('annotationStatus').textContent=saveMessage;
    saveQueue=saveQueue.catch(()=>{}).then(()=>request('/api/videos/'+id+'/annotations',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(document)})).then(()=>{
      if(loadedFor===id)saveMessage='NOTES SAVED';
    }).catch(error=>{if(loadedFor===id){saveMessage='NOTES NOT SAVED';showError(error.message)}}).finally(()=>{pending--;if(loadedFor===id)$('annotationStatus').textContent=pending?'SAVING NOTES…':saveMessage});
  }
  async function refreshLibrary(){
    libraryLoaded=true;
    try{
      const clips=await request('/api/videos');
      $('recentClips').replaceChildren(new Option('Recent clips',''),...clips.map(info=>new Option(info.name,info.id)));
      $('recentClips').hidden=!clips.length;
    }catch(error){libraryLoaded=false}
  }
  $('recentClips').addEventListener('change',async()=>{
    const id=$('recentClips').value;if(!id||busy)return;busy=true;player.pause();
    try{
      const info=await request('/api/videos/'+id);
      videoInfo=info;line=structuredClone(info.line||defaultLine);uiMode='video';
      render(await request('/api/videos/'+id+'/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({line})}));
    }catch(error){showError(error.message)}finally{busy=false;$('recentClips').value='';if(currentStatus)render(currentStatus)}
  });
  function attach(info){
    refreshLibrary();
    const token=++loadToken;loadedFor=info.id;loaded=false;marks=[];draft=null;saveMessage='LOADING CLIP…';
    player.pause();player.src='/api/videos/'+info.id+'/playback';player.poster=info.preview_url;player.muted=true;$('muteVideo').textContent='Muted';player.load();
    request('/api/videos/'+info.id+'/annotations').then(document=>{
      if(token!==loadToken)return;marks=document.marks;loaded=true;saveMessage='NOTES SAVED';renderMarks();if(currentStatus)render(currentStatus);
    }).catch(error=>{if(token===loadToken){saveMessage='NOTES UNAVAILABLE';showError(error.message)}});
  }
  function renderStudio(status,isActive){
    active=isActive;
    const video=uiMode==='video',chosen=video&&videoInfo;
    if(video&&!libraryLoaded)refreshLibrary();
    $('recentClips').disabled=isActive||busy||videoLoading;
    $('stageLabel').textContent=video?'01 / THE CANVAS':'01 / LIVE OBSERVATION';
    $('drawingTools').hidden=!video;
    if(chosen&&loadedFor!==videoInfo.id)attach(videoInfo);
    const showPlayer=!!chosen&&!active;
    player.hidden=!showPlayer;
    $('transport').hidden=!chosen;
    if(showPlayer){$('feed').hidden=true;$('placeholder').hidden=true}
    if(active||!video)player.pause();
    $('lineEditor').toggleAttribute('hidden',!chosen||active||videoLoading);
    $('lineEditor').classList.toggle('passive',tool!=='line');
    $('lineEditor').setAttribute('tabindex',tool==='line'?'0':'-1');
    layer.toggleAttribute('hidden',!chosen);
    layer.classList.toggle('drawing',!!chosen&&!active&&loaded&&['pen','rectangle','arrow','text'].includes(tool));
    $('lineHelp').hidden=!chosen||active||tool!=='line';
    $('playbackNote').textContent=active&&video?'Processing preview · detection boxes appear as frames are analyzed.':chosen?'Source playback · pause to draw, or scrub to choose your counting point.':'A counting line measures crossings. Drawings tell the story.';
    $('annotationStatus').textContent=chosen?(pending?'SAVING NOTES…':saveMessage):'NO CLIP LOADED';
    document.querySelectorAll('[data-tool],[data-ink]').forEach(el=>el.disabled=!chosen||active||!loaded);
    $('undoMark').disabled=!chosen||active||!loaded||!marks.length;
    $('exportNotes').disabled=!chosen||!loaded;
    $('noteText').disabled=!chosen||active;
    $('markScope').disabled=!chosen||active;
    $('playPause').disabled=!chosen||active||!player.readyState;
    $('seekVideo').disabled=!chosen||active||!Number.isFinite(player.duration);
    $('playSpeed').disabled=!chosen||active;$('muteVideo').disabled=!chosen||active;
    if(video&&!chosen){$('previewTitle').textContent='Something in motion.';$('previewHint').textContent='Bring a video. Give the movement a meaning.'}
    if(chosen)renderMarks();
  }
  function point(event){const r=layer.getBoundingClientRect();return[Math.max(0,Math.min(1,(event.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(event.clientY-r.top)/r.height))]}
  layer.addEventListener('pointerdown',event=>{
    if(active||!loaded||!['pen','rectangle','arrow','text'].includes(tool))return;
    if(marks.length>=200){showError('This clip has 200 drawings. Undo a mark before adding another.');return}
    player.pause();const p=point(event),moment=$('markScope').value==='moment',time=player.currentTime||0;
    draft={kind:tool,points:[p],color:ink,text:tool==='text'?$('noteText').value.trim():'',start:moment?Math.max(0,time-1):0,end:moment?time+1:null};
    if(tool==='text'){
      if(!draft.text){draft=null;showError('Write a text label, then click the video to place it.');return}
      marks.push(draft);draft=null;save();renderMarks();return;
    }
    if(tool!=='pen')draft.points.push([...p]);
    layer.setPointerCapture(event.pointerId);renderMarks();
  });
  layer.addEventListener('pointermove',event=>{
    if(!draft)return;const p=point(event);
    if(draft.kind==='pen'){if(draft.points.length<600)draft.points.push(p)}else draft.points[1]=p;
    renderMarks();
  });
  layer.addEventListener('pointerup',event=>{
    if(!draft)return;
    if(draft.points.length>=2){marks.push(draft);save()}
    draft=null;if(layer.hasPointerCapture(event.pointerId))layer.releasePointerCapture(event.pointerId);renderMarks();
    if(currentStatus)render(currentStatus);
  });
  layer.addEventListener('pointercancel',()=>{draft=null;renderMarks()});
  document.querySelectorAll('[data-tool]').forEach(el=>el.addEventListener('click',()=>setTool(el.dataset.tool)));
  document.querySelectorAll('[data-ink]').forEach(el=>el.addEventListener('click',()=>{ink=el.dataset.ink;document.querySelectorAll('[data-ink]').forEach(button=>{button.classList.toggle('selected',button.dataset.ink===ink);button.setAttribute('aria-pressed',String(button.dataset.ink===ink))})}));
  $('undoMark').addEventListener('click',()=>{if(!marks.length||active)return;marks.pop();save();renderMarks();if(currentStatus)render(currentStatus)});
  $('exportNotes').addEventListener('click',()=>{
    const blob=new Blob([JSON.stringify({app:'Crosscut',video:videoInfo.name,version:1,line,marks},null,2)],{type:'application/json'});
    const url=URL.createObjectURL(blob),anchor=document.createElement('a');anchor.href=url;anchor.download='crosscut-annotations.json';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  function updatePlayback(){
    $('playTime').textContent=formatTime(player.currentTime);$('playDuration').textContent=formatTime(player.duration);
    if(Number.isFinite(player.duration)){$('seekVideo').max=player.duration;$('seekVideo').value=player.currentTime}
    $('playPause').textContent=player.paused?'▶':'Ⅱ';$('playPause').setAttribute('aria-label',player.paused?'Play video':'Pause video');renderMarks();
  }
  ['loadedmetadata','timeupdate','play','pause','ended','seeked','canplay'].forEach(event=>player.addEventListener(event,()=>{updatePlayback();if(event==='loadedmetadata'||event==='canplay'){if(currentStatus)render(currentStatus)}}));
  player.addEventListener('error',()=>{if(loadedFor&&uiMode==='video'){saveMessage='PLAYBACK UNAVAILABLE';showError('This clip could not be prepared for playback. Check that FFmpeg is installed, or upload H.264 MP4.')}});
  $('playPause').addEventListener('click',async()=>{if(active)return;if(player.paused){try{await player.play()}catch(error){showError('Playback could not start. Try H.264 MP4.')}}else player.pause()});
  $('seekVideo').addEventListener('input',()=>{player.currentTime=Number($('seekVideo').value);updatePlayback()});
  $('playSpeed').addEventListener('change',()=>player.playbackRate=Number($('playSpeed').value));
  $('muteVideo').addEventListener('click',()=>{player.muted=!player.muted;$('muteVideo').textContent=player.muted?'Muted':'Sound';$('muteVideo').setAttribute('aria-label',player.muted?'Unmute video':'Mute video')});
  function showDemo(){
    $('demoDialog').showModal();
    if(!matchMedia('(prefers-reduced-motion: reduce)').matches)$('demoVideo').play().catch(()=>{});
  }
  $('watchDemo').addEventListener('click',showDemo);$('emptyDemo').addEventListener('click',showDemo);
  $('closeDemo').addEventListener('click',()=>$('demoDialog').close());$('demoDialog').addEventListener('close',()=>$('demoVideo').pause());
  window.addEventListener('beforeunload',event=>{if(pending){event.preventDefault();event.returnValue=''}});
  window.studio={render:renderStudio};
})();
