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
