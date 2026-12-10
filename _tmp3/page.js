
const q=s=>document.querySelector(s), qa=s=>[...document.querySelectorAll(s)];
qa('.card-head').forEach(h=>h.addEventListener('click',()=>{
  const c=h.parentElement; c.classList.toggle('open');
  h.querySelector('.fold').textContent=c.classList.contains('open')?'−':'+';
}));
q('#allOpen').onclick=()=>{qa('.card').forEach(c=>{c.classList.add('open');c.querySelector('.fold').textContent='−'});
  qa('.chapter.folded').forEach(c=>{c.classList.add('openfold');const f=c.querySelector('.fold');if(f)f.textContent='−'})};
q('#allClose').onclick=()=>{qa('.card').forEach(c=>{c.classList.remove('open');c.querySelector('.fold').textContent='+'})};
const search=q('#search');
search.addEventListener('input',()=>{
  const v=search.value.trim().toLowerCase();
  document.body.classList.toggle('searching',!!v);
  let hits=0;
  qa('.card').forEach(c=>{
    const ok=!v||c.textContent.toLowerCase().includes(v);
    c.classList.toggle('hide',!ok); if(ok)hits++;
  });
  qa('.chapter').forEach(ch=>{
    ch.classList.toggle('hide',!ch.querySelector('.card:not(.hide)'));
  });
  qa('.part').forEach(p=>{
    p.classList.toggle('hide',!p.querySelector('.card:not(.hide)'));
  });
  q('#hit').textContent=v?hits+' 条匹配':'';
  q('.empty').classList.toggle('show',v&&hits===0);
});
document.addEventListener('keydown',e=>{if(e.key==='/'&&document.activeElement!==search){e.preventDefault();search.focus()}});
q('.menu-btn').onclick=()=>document.body.classList.toggle('nav-open');
qa('aside a').forEach(a=>a.addEventListener('click',()=>document.body.classList.remove('nav-open')));
const obs=new IntersectionObserver(es=>{
  es.forEach(e=>{ if(e.isIntersecting){
    qa('.toc-item.active,.toc-ch.active').forEach(x=>x.classList.remove('active'));
    const link=qa('aside a').find(a=>a.getAttribute('href')==='#'+e.target.id);
    if(link)link.classList.add('active');
  }});
},{rootMargin:'-15% 0px -75% 0px'});
qa('.card,.chapter').forEach(el=>obs.observe(el));
/* 待核实章节默认收起 */
qa('.chapter.folded .chapter-title').forEach(h=>h.addEventListener('click',()=>{
  h.parentElement.classList.toggle('openfold');
  const f=h.querySelector('.fold'); if(f) f.textContent=h.parentElement.classList.contains('openfold')?'−':'+';
}));
/* 点图放大 */
const lb=q('#lb'), lbImg=lb.querySelector('img');
document.addEventListener('click',e=>{
  const img=e.target.closest('.doc img');
  if(!img) return;
  lbImg.src=img.src; lb.classList.add('on'); document.body.style.overflow='hidden';
});
const closeLb=()=>{lb.classList.remove('on'); lbImg.src=''; document.body.style.overflow=''};
lb.addEventListener('click',closeLb);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&lb.classList.contains('on'))closeLb()});
/* 意见箱 */
const sf=q('#sf');
if(sf){
  sf.addEventListener('submit',async e=>{
    e.preventDefault();
    const text=q('#sug-text').value.trim();
    const type=q('#sug-type').value;
    const contact=q('#sug-contact').value.trim();
    const msg=q('#sug-msg'); const btn=sf.querySelector('button');
    if(!text){msg.textContent='先写点什么吧。';return;}
    const endpoint="https://api.web3forms.com/submit";
    const key="f6cca816-9bb3-4902-81aa-a3fe6ef13676";
    if(!key){
      const body=encodeURIComponent('类型：'+type+'\n联系方式：'+(contact||'（未填）')+'\n页面：'+location.href+'\n\n'+text);
      location.href='mailto:2071928732@qq.com?subject='+encodeURIComponent('北语生存指南·意见箱')+'&body='+body;
      msg.textContent='已打开邮件客户端，点发送即可。';
      return;
    }
    btn.disabled=true;msg.textContent='发送中…';
    try{
      const r=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json','Accept':'application/json'},
        body:JSON.stringify({access_key:key,subject:"北语生存指南·意见箱",from_name:"BLCU Guide 意见箱",
          type,contact:contact||"（未填）",message:text,page:location.href,time:new Date().toISOString(),botcheck:false})});
      if(!r.ok) throw new Error('HTTP '+r.status);
      sf.reset();msg.textContent='收到了，谢谢。';
    }catch(err){msg.textContent='没发出去，可以发邮件到 2071928732@qq.com。';}
    btn.disabled=false;
  });
}
