// All document strings go through textContent. No remote lookup for search or previews.
window.archiveView = (() => {
    const get = id => document.getElementById('lib-' + id);
    const labels = {all:'All files', review:'To review', overdue:'Overdue', failed:'Failed', tax:'Tax records'};
    const state = {queue:'all', page:1, active:null};
    let seq = 0, timer;
    function node(tag, name, value) {
        const el = document.createElement(tag);
        el.className = name;
        if (value !== undefined) el.textContent = value;
        return el;
    }
    function button(label, fn, name='') {
        const el = node('button', name, label);
        el.type = 'button';
        el.addEventListener('click', fn);
        return el;
    }
    const date = value => new Intl.DateTimeFormat('en-GB',{day:'numeric', month:'short',year:'numeric'}).format(new Date(value));
    function preview(doc) {
        state.active = doc.id;
        const el = get('preview');
        for (const row of get('items').children) row.setAttribute('aria-pressed',String(row.dataset.id===doc.id));
        const meta = node('dl','');
        for (const [label,text] of [['From',doc.sender],['Type',doc.type],['Date',date(doc.date)],
            ['File size',formatFileSize(doc.size)],['Reminder',doc.reminder && date(doc.reminder)]]) {
            if (text) meta.append(node('dt','',label),node('dd','',text));
        }
        const controls = node('div','lib-actions');
        const download = node('a','', 'Download');
        download.href = '/api/documents/'+encodeURIComponent(doc.id)+'/download';
        download.download = doc.filename;
        controls.append(button('Open document',()=>openDocumentModal(doc.id),'lib-primary'),download);
        el.replaceChildren(node('div','lib-kicker','QUICK PREVIEW'),node('h2','',doc.title),
            node('p','lib-original',doc.filename),controls,meta,
            node('p','lib-excerpt',doc.excerpt || 'No extracted text yet. Open this document to check processing.'));
    }
    function display(data) {
        state.page=data.page;
        get('queues').replaceChildren(...Object.entries(labels).map(([key,title])=>{
            const b=button(title,()=>{state.queue=key;state.page=1;refresh()});
            b.append(node('span','',data.counts[key]));
            b.setAttribute('aria-pressed',String(state.queue===key));
            return b;
        }));
        const items=get('items');
        items.replaceChildren();
        for (const doc of data.items) {
            const row = button('',()=>{
                preview(doc);
                if (matchMedia('(max-width: 860px)').matches) get('preview').scrollIntoView({block:'start'});
            },'lib-doc');
            row.dataset.id = doc.id;
            const ext = doc.filename.includes('.') ? doc.filename.split('.').pop().toUpperCase().slice(0,4) : 'FILE';
            const main = node('span','lib-info');
            main.append(node('strong','',doc.title===doc.filename ? doc.title.replace(/\.[^.]+$/,'') : doc.title),node('span','',[doc.sender,doc.type,doc.tax?'Tax':null].filter(Boolean).join(' · ') || formatFileSize(doc.size)));
            row.append(node('span',ext==='PDF'?'lib-ext pdf':'lib-ext',ext),main,
                node('time','',date(doc.date)),node('span','lib-state '+doc.status.toLowerCase(),doc.status));
            row.addEventListener('dblclick',()=>openDocumentModal(doc.id));
            items.append(row);
        }
        if (data.items.length) {
            preview(data.items.find(d=>d.id===state.active) || data.items[0]);
        } else {
            const empty=node('div','lib-empty');
            const filtered=get('query').value.trim()||state.queue!=='all';
            empty.append(node('i','fa-regular fa-folder-open'),node('h2','',filtered?'No matching documents':'Your library is ready'),
                node('p','',filtered?'Try a different search or choose another queue.':'Upload a PDF, scan or text file. You can search extracted text without an AI account.'),
                filtered?button('Clear filters',()=>search(''),'lib-primary'):button('Upload a file',()=>showTab('upload'),'lib-primary'));
            items.append(empty);
            get('preview').replaceChildren(node('div','lib-kicker','QUICK PREVIEW'),node('p','lib-original','Select a document to see its details and text here.'));
        }
        get('count').textContent=data.counts[state.queue]+(data.counts[state.queue]===1?' file':' files')+' · Page '+data.page+' of '+data.pages;
        get('prev').disabled=data.page<=1;
        get('next').disabled=data.page>=data.pages;
    }
    async function refresh() {
        clearTimeout(timer);
        const current=++seq;
        const params=new URLSearchParams({q:get('query').value.trim(),queue:state.queue,page:state.page,order:get('sort').value});
        get('count').textContent='Loading…';
        try {
            const response=await authenticatedFetch('/api/library/?'+params);
            if(!response.ok) throw new Error();
            const data=await response.json();
            if(current===seq) display(data);
        } catch {
            if(current!==seq) return;
            get('count').textContent='Could not load the library.';
            get('items').replaceChildren(button('Try again',refresh));
            get('preview').replaceChildren();
        }
    }
    function search(q){
        get('query').value=q;
        state.page=1;
        state.queue='all';
        showTab('library');
    }
    get('sort').onchange=()=>{state.page=1;refresh()};
    get('query').oninput=()=>{seq++;state.page=1;clearTimeout(timer);timer=setTimeout(refresh,240)};
    get('query').onkeydown=event=>{if(event.key==='Enter'&&!event.isComposing)refresh()};
    get('refresh').onclick=refresh;
    get('prev').onclick=()=>{state.page--;refresh()};
    get('next').onclick=()=>{state.page++;refresh()};
    document.addEventListener('keydown',e=>{
        if(e.key==='/'&&!e.metaKey&&!e.ctrlKey&&!e.altKey&&!document.querySelector('.modal.show')&&
           document.body.classList.contains('in-library')&&!e.target.closest('input,textarea,select,[contenteditable]')){
            e.preventDefault();get('query').focus();
        }
    });
    document.addEventListener('hidden.bs.modal',()=>{if(document.body.classList.contains('in-library'))refresh()});
    return {refresh,search};
})();
