"use strict";
const $ = id => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const state = {user:null, csrf:"", titles:[], view:"catalog", filter:"all", active:null, detail:null, accountMode:"login", adminRows:[]};
const cards = new Map();
let detailRequest;
let toastTimer;
let searchTimer;
let viewRequest=0;
let pendingView;
let adminRequest=0;
const motion = {duration:280,ease:[.22,1,.36,1]};
const animations=new Map();
const revealed=new WeakSet();
const enter=[{opacity:0,transform:"translateY(8px)"},{opacity:1,transform:"none"}];

function el(tag,text="",className="") {
    const item=document.createElement(tag);
    item.textContent=text;
    item.className=className;
    return item;
}
function button(text,handler,className="outline") {
    const item=el("button",text,className);
    item.type="button";
    item.addEventListener("click",handler);
    return item;
}
function notify(message) {
    $("toast").textContent=message;
    $("toast").classList.add("visible");
    clearTimeout(toastTimer);
    toastTimer=setTimeout(()=>$("toast").classList.remove("visible"),3500);
}
async function api(path,method="GET",body,signal) {
    const response=await fetch("/api/"+path,{method,signal,headers:{"Content-Type":"application/json","X-CSRF-Token":state.csrf},body:body===undefined?undefined:JSON.stringify(body)});
    const result=await response.json();
    if(!response.ok) throw new Error(result.error||"Unable to complete this action.");
    return result;
}
async function busy(control,action) {
    if(control.disabled) return;
    setPending(control,true);
    try { await action(); } catch(error) { notify(error.message); }
    finally {setPending(control,false);}
}
function setPending(control,pending) {
    control.disabled=pending;
    if(pending) control.setAttribute("aria-busy","true");
    else control.removeAttribute("aria-busy");
}
function cancelMotion(element) {
    const record=animations.get(element);
    if(!record) return;
    animations.delete(element);
    record.animation.cancel();
    Object.assign(element.style,record.inline);
}
function animate(element,frames,options={}) {
    cancelMotion(element);
    if(reduced.matches||!window.Motion) return null;
    const {duration,delay=0,ease,hold=false}={...motion,...options};
    const keyframes=Object.fromEntries(Object.keys(frames[0]).map(key=>[key,frames.map(frame=>frame[key])]));
    const inline=Object.fromEntries(Object.keys(keyframes).map(key=>[key,element.style[key]]));
    const animation=window.Motion.animateMini(element,keyframes,{duration:duration/1000,delay:delay/1000,ease});
    animations.set(element,{animation,inline});
    animation.then(()=>{
        if(animations.get(element)?.animation===animation&&!hold) cancelMotion(element);
    },()=>{});
    return animation;
}
reduced.addEventListener("change",()=>{
    if(reduced.matches) for(const {animation} of animations.values()) animation.complete();
});
function skeleton(target,loading) {
    target.replaceChildren(...(loading?[$("loading-template").content.cloneNode(true)]:[]));
}
function openDialog(dialog) {
    dialog.returnFocus=document.activeElement;
    dialog.showModal();
    document.documentElement.classList.add("modal-open");
    animate(dialog,[{opacity:0,transform:"translateY(22px) scale(.985)"},{opacity:1,transform:"none"}]);
}
async function closeDialog(dialog) {
    if(dialog.dataset.closing) return;
    dialog.dataset.closing="true";
    const style=getComputedStyle(dialog);
    const from={opacity:style.opacity,transform:style.transform};
    const animation=animate(dialog,[from,{opacity:0,transform:"translateY(10px) scale(.99)"}],{duration:170,ease:"easeIn",hold:true});
    if(animation) await animation;
    dialog.close();
    cancelMotion(dialog);
    delete dialog.dataset.closing;
    if(!document.querySelector("dialog[open]")) document.documentElement.classList.remove("modal-open");
    dialog.returnFocus?.focus({preventScroll:true});
}
for(const dialog of document.querySelectorAll("dialog")) {
    dialog.querySelector("[data-close]")?.addEventListener("click",()=>closeDialog(dialog));
    dialog.addEventListener("cancel",event=>{event.preventDefault();closeDialog(dialog);});
    dialog.addEventListener("click",event=>{
        if(event.target!==dialog) return;
        const rect=dialog.getBoundingClientRect();
        if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom) closeDialog(dialog);
    });
}
function confirmRemoval(message) {
    $("confirm-message").textContent=message;
    openDialog($("confirmation"));
    return new Promise(resolve=>{
        $("confirmation").addEventListener("close",()=>resolve(false),{once:true});
        $("confirm-cancel").onclick=()=>closeDialog($("confirmation"));
        $("confirm-yes").onclick=()=>{resolve(true);closeDialog($("confirmation"));};
    });
}
function artwork(frame,title,eager=false) {
    frame.classList.remove("art-ready");
    frame.replaceChildren(el("span",title.name));
    const source=window.screenShelfArtwork[title.name];
    if(!source) return;
    const image=new Image();
    image.alt=title.name+" promotional poster";
    image.loading=eager?"eager":"lazy";
    image.decoding="async";
    image.referrerPolicy="no-referrer";
    image.onload=()=>{
        if(image.parentElement!==frame) return;
        if(image.naturalWidth>=image.naturalHeight) {image.remove();return;}
        frame.classList.add("art-ready");
        image.dataset.dimensions=image.naturalWidth+"×"+image.naturalHeight;
    };
    image.onerror=()=>image.remove();
    image.src=source.url;
    frame.append(image);
}
function type(title) {return (title.is_anime?"Anime · ":"")+title.format;}
function rating(title) {return title.avg_rating?"★ "+Number(title.avg_rating).toFixed(1)+" / 10":"No ratings yet";}
async function loadSession() {
    const result=await api("session");
    state.user=result.user;state.csrf=result.csrf;
    $("account-button").textContent=state.user?state.user.username:"Sign in";
    $("admin-nav").hidden=state.user?.role!=="Admin";
}
async function refreshCatalog() {
    state.titles=await api("titles");
    $("watch-count").textContent=state.titles.filter(t=>t.watch_status).length||"";
    if(state.active) state.active=state.titles.find(t=>t.title_id===state.active.title_id);
    renderCards(false);
}
function requireAccount() {
    if(state.user) return true;
    showAccount("login");
    return false;
}
function updateCard(card,title) {
    card.titleData=title;
    card.querySelector(".title-button").textContent=title.name;
    card.querySelector(".card-type").textContent=type(title);
    card.querySelector(".card-meta").textContent=[title.release_year,title.genres[0]].filter(Boolean).join(" · ");
    card.querySelector(".card-rating").textContent=title.watch_status||rating(title);
    const save=card.querySelector(".save-button");
    save.textContent=title.watch_status?"✓":"+";
    save.setAttribute("aria-label",(title.watch_status?"Remove ":"Add ")+title.name+(title.watch_status?" from":" to")+" watchlist");
    save.setAttribute("aria-pressed",String(Boolean(title.watch_status)));
}
function makeCard(title) {
    if(cards.has(title.title_id)) {
        const card=cards.get(title.title_id);
        if(card.titleData.name!==title.name) artwork(card.querySelector(".poster"),title);
        updateCard(card,title);return card;
    }
    const card=el("article","","card");
    const poster=el("div","","poster");
    artwork(poster,title);
    const copy=el("div","","card-copy");
    const heading=el("h3");
    heading.append(button(title.name,()=>showDetails(card.titleData),"title-button"));
    copy.append(el("p","","card-type"),heading,el("p","","card-meta"),el("p","","card-rating"));
    const save=button("+",()=>busy(save,()=>toggleWatch(card.titleData)),"save-button");
    card.append(poster,copy,save);
    updateCard(card,title);
    cards.set(title.title_id,card);
    return card;
}
function category(title) {
    if(title.is_anime) return "anime";
    return title.format==="Movie"?"movies":"series";
}
const categoryLabels={movies:"Movies",series:"TV Series",anime:"Anime"};
const catalogSections=new Map();

function placeCards(container, next) {
    const selected=new Set(next);
    for(const child of [...container.children]) if(!selected.has(child)) child.remove();
    next.forEach((child,index)=>{
        if(container.children[index]!==child) container.insertBefore(child,container.children[index]||null);
    });
}

function renderCards(withMotion=true,moveCards=false) {
    const term=$("search").value.trim().toLowerCase();
    const matches=state.titles.filter(t=>
        (state.view!=="watchlist"||t.watch_status)&&
        (state.filter==="all"||state.filter===category(t))&&
        [t.name,...t.genres].some(s=>s.toLowerCase().includes(term))
    );
    matches.sort((a,b)=>{
        if($("sort").value==="new") return (b.release_year||0)-(a.release_year||0)||a.name.localeCompare(b.name);
        if($("sort").value==="rating") return (b.avg_rating||0)-(a.avg_rating||0)||a.name.localeCompare(b.name);
        return a.name.localeCompare(b.name);
    });
    const gallery=$("gallery");
    const previous=new Map([...gallery.querySelectorAll(".card")].map(card=>[card,card.getBoundingClientRect()]));
    for(const card of previous.keys()) cancelMotion(card);
    const sections=[];
    const next=[];
    for(const [key,label] of Object.entries(categoryLabels)) {
        const genres=new Map();
        for(const title of matches.filter(title=>category(title)===key)) {
            const genre=title.genres[0]||"Other genres";
            if(!genres.has(genre)) genres.set(genre,[]);
            const card=makeCard(title);
            genres.get(genre).push(card);
            next.push(card);
        }
        if(!genres.size) continue;
        if(!catalogSections.has(key)) {
            const section=el("section","","catalog-category");
            section.append(el("h3",label));
            catalogSections.set(key,{section,rows:new Map()});
        }
        const {section,rows}=catalogSections.get(key);
        const shown=[section.firstElementChild];
        for(const genre of [...genres.keys()].sort()) {
            if(!rows.has(genre)) {
                const row=el("section","","genre-row");
                row.append(el("h4",genre),el("div","","gallery"));
                rows.set(genre,row);
            }
            const row=rows.get(genre);
            placeCards(row.lastElementChild,genres.get(genre));
            shown.push(row);
        }
        placeCards(section,shown);
        sections.push(section);
    }
    placeCards(gallery,sections);
    for(const section of sections) {
        if(revealed.has(section)) continue;
        revealed.add(section);
        window.Motion?.inView(section.firstElementChild,heading=>{animate(heading,enter);});
    }
    if(withMotion&&!reduced.matches) {
        next.forEach((card,index)=>{
            const before=previous.get(card);
            const after=card.getBoundingClientRect();
            if(after.bottom<0||after.top>window.innerHeight) return;
            if(before) {
                const dx=before.left-after.left,dy=before.top-after.top;
                if(moveCards&&(dx||dy)) animate(card,[{transform:"translate("+dx+"px,"+dy+"px)"},{transform:"none"}]);
            } else animate(card,[{opacity:.55},{opacity:1}],{delay:Math.min(index*12,60)});
        });
    }
    $("result-count").textContent=matches.length+(matches.length===1?" title":" titles");
    $("empty").hidden=matches.length>0;
    $("empty").textContent=state.view==="watchlist"?"Your next watch starts here. Add a title from Discover.":"No titles match. Try another search or filter.";
}
async function toggleWatch(title) {
    if(!requireAccount()) return;
    const removing=Boolean(title.watch_status);
    await api("watchlist/"+title.title_id,removing?"DELETE":"PUT",removing?undefined:{status:"Plan to Watch",last_episode_id:null});
    await refreshCatalog();
    if(state.active?.title_id===title.title_id) renderDetail();
    notify(removing?"Removed from your watchlist.":"Added to your watchlist.");
}
async function setView(view) {
    if(view!=="catalog"&&!requireAccount()) return;
    if(view===(pendingView||state.view)) return;
    const request=++viewRequest;
    pendingView=view;
    const library=$("library");
    const exit=animate(library,[{opacity:Number(getComputedStyle(library).opacity)},{opacity:.25}],{duration:150,hold:true});
    if(exit) await exit;
    if(request!==viewRequest) return;
    pendingView=null;
    state.view=view;
    for(const control of document.querySelectorAll("[data-view]")) control.setAttribute("aria-pressed",String(control.dataset.view===view));
    $("hero").hidden=view!=="catalog"||!$("featured-title").textContent;
    $("library-heading").textContent={catalog:"Browse catalog",watchlist:"Your watchlist",reviews:"Your reviews",admin:"Catalog workspace"}[view];
    $("catalog-tools").hidden=!["catalog","watchlist"].includes(view);
    $("gallery").hidden=$("catalog-tools").hidden;
    $("review-history").hidden=view!=="reviews";
    $("admin-workspace").hidden=view!=="admin";
    $("empty").hidden=true;
    const loadsContent=view==="reviews"||view==="admin";
    $("result-count").textContent=loadsContent?"Loading…":"";
    if(view==="reviews") $("review-history").replaceChildren();
    if(view==="admin") $("admin-rows").replaceChildren();
    skeleton($("view-loading"),loadsContent);
    animate(library,enter);
    try {
        if(view==="reviews") await showHistory();
        else if(view==="admin") await loadAdmin();
        else renderCards(false);
    } catch(error){
        if(request===viewRequest) {$("result-count").textContent="Unavailable";notify(error.message);}
    } finally {
        if(request===viewRequest) skeleton($("view-loading"),false);
    }
}
for(const control of document.querySelectorAll("[data-view]")) control.onclick=()=>setView(control.dataset.view);
for(const control of document.querySelectorAll("[data-filter]")) control.onclick=()=>{
    state.filter=control.dataset.filter;
    for(const item of document.querySelectorAll("[data-filter]")) item.setAttribute("aria-pressed",String(item===control));
    renderCards();
};
$("search").oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>renderCards(),100);};
$("sort").onchange=()=>renderCards(true,true);
document.addEventListener("keydown",event=>{
    if(event.key==="/"&&!document.querySelector("dialog[open]")&&!event.target.matches("input,textarea,select")) {
        event.preventDefault();$("search").focus();
    }
});

function showAccount(mode) {
    state.accountMode=mode;
    const profile=mode==="profile",register=mode==="register";
    $("account-heading").textContent=profile?"Your account.":register?"Make it yours.":"Welcome back.";
    $("username-label").hidden=!profile&&!register;
    $("country-label").hidden=!profile;
    $("email-label").hidden=profile;
    $("password-label").hidden=profile;
    const form=$("account-form");
    form.reset();
    form.elements.username.required=profile||register;
    form.elements.email.required=!profile;
    form.elements.password.required=!profile;
    form.elements.password.autocomplete=register?"new-password":"current-password";
    if(profile) {
        form.elements.username.value=state.user.username;
        form.elements.country.value=state.user.country||"";
    }
    form.querySelector(".form-error").textContent="";
    $("account-submit").textContent=profile?"Save profile":register?"Create account":"Sign in";
    $("account-switch").hidden=profile;
    $("account-switch").textContent=register?"Already a member? Sign in":"Create an account";
    $("logout").hidden=!profile;
    if(!$("account").open) openDialog($("account"));
}
$("account-button").onclick=()=>showAccount(state.user?"profile":"login");
$("account-switch").onclick=()=>showAccount(state.accountMode==="login"?"register":"login");
$("account-form").onsubmit=async event=>{
    event.preventDefault();
    const form=event.currentTarget,submit=$("account-submit");
    setPending(submit,true);
    try {
        await api(state.accountMode==="profile"?"profile":state.accountMode,state.accountMode==="profile"?"PATCH":"POST",Object.fromEntries(new FormData(form)));
        await loadSession();await refreshCatalog();
        await closeDialog($("account"));
        if(state.active) renderDetail();
        notify(state.accountMode==="profile"?"Profile updated.":"Welcome, "+state.user.username+".");
    } catch(error) {form.querySelector(".form-error").textContent=error.message;}
    finally {setPending(submit,false);}
};
$("logout").onclick=()=>busy($("logout"),async()=>{
    await api("logout","POST");
    await loadSession();await refreshCatalog();await closeDialog($("account"));await setView("catalog");
    if(state.active) renderDetail();
    notify("Signed out.");
});

async function showDetails(title) {
    state.active=title;state.detail=null;
    $("detail-heading").textContent=title.name;
    $("detail-meta").textContent=[type(title),title.release_year].filter(Boolean).join(" · ");
    $("detail-rating").textContent=rating(title);
    $("detail-synopsis").textContent=title.synopsis||"";
    artwork($("detail-poster"),title,true);
    const source=window.screenShelfArtwork[title.name];
    $("poster-source").hidden=!source;
    if(source) $("poster-source").href=source.source||source.url;
    skeleton($("panel-overview"),true);
    $("panel-progress").replaceChildren();
    $("panel-reviews").replaceChildren();
    $("detail-save").disabled=true;
    selectTab("overview",false);
    if(!$("details").open) openDialog($("details"));
    detailRequest?.abort();
    detailRequest=new AbortController();
    try {
        const details=await api("titles/"+title.title_id,"GET",undefined,detailRequest.signal);
        if(state.active?.title_id!==title.title_id) return;
        state.detail=details;renderDetail();
    } catch(error) {if(error.name!=="AbortError") $("panel-overview").textContent=error.message;}
}
$("details").addEventListener("close",()=>{detailRequest?.abort();state.active=null;state.detail=null;});
function selectTab(name,withMotion=true) {
    for(const tab of document.querySelectorAll("[data-tab]")) {
        const chosen=tab.dataset.tab===name;
        tab.setAttribute("aria-selected",String(chosen));
        tab.tabIndex=chosen?0:-1;
        $("panel-"+tab.dataset.tab).hidden=!chosen;
    }
    if(withMotion) animate($("panel-"+name),[{opacity:0,transform:"translateY(8px)"},{opacity:1,transform:"none"}],{duration:240});
}
for(const tab of document.querySelectorAll("[data-tab]")) {
    tab.onclick=()=>selectTab(tab.dataset.tab);
    tab.onkeydown=event=>{
        const tabs=[...document.querySelectorAll("[data-tab]")];
        if(!["ArrowLeft","ArrowRight","Home","End"].includes(event.key))return;
        event.preventDefault();
        let index=tabs.indexOf(tab);
        if(event.key==="Home")index=0;
        else if(event.key==="End")index=tabs.length-1;
        else index=(index+(event.key==="ArrowRight"?1:-1)+tabs.length)%tabs.length;
        tabs[index].focus();selectTab(tabs[index].dataset.tab);
    };
}
function section(label,rows) {
    const result=el("section","","detail-section");
    result.append(el("h3",label));
    for(const [first,second,url] of rows) {
        const row=el("div","","detail-row");
        row.append(el("span",first),el("span",second,"muted"));
        if(url&&/^https?:\/\//i.test(url)) {
            const link=el("a","Source ↗");link.href=url;link.target="_blank";link.rel="noopener noreferrer";row.append(link);
        }
        result.append(row);
    }
    return result;
}
function field(form,label,name,type="text",value="",options) {
    const wrapper=el("label",label);
    const input=el(options?"select":type==="textarea"?"textarea":"input");
    input.name=name;
    if(options) for(const [key,text] of options) {
        const option=el("option",text);option.value=key;input.append(option);
    }
    else if(type!=="textarea")input.type=type;
    input.value=value??"";
    wrapper.append(input);form.append(wrapper);
    return input;
}
function formFooter(form,text) {
    const error=el("p","","form-error");error.setAttribute("role","alert");
    const submit=el("button",text,"gold");submit.type="submit";
    form.append(error,submit);
    return {error,submit};
}
function renderDetail() {
    if(!state.active||!state.detail)return;
    const t=state.active,d=state.detail;
    $("detail-rating").textContent=rating(t)+" · "+t.review_count+" reviews";
    $("detail-save").disabled=false;
    $("detail-save").textContent=t.watch_status?"Manage progress":"＋ Add to watchlist";
    const overview=$("panel-overview");overview.replaceChildren();
    if(t.genres.length)overview.append(section("Genres",[[t.genres.join(" · "),""]]));
    const cast=d.credits.filter(credit=>credit.character_name);
    const crew=d.credits.filter(credit=>!credit.character_name);
    if(crew.length)overview.append(section("Key crew",crew.map(credit=>[credit.name,credit.role_type])));
    if(cast.length)overview.append(section("Cast",cast.map(credit=>[credit.name,credit.character_name])));
    if(d.box_office.length) {
        overview.append(section("Box office",d.box_office.map(b=>[
            b.region,Number(b.gross_amount).toLocaleString()+" "+b.currency+" · "+(b.as_of_date?"As of "+b.as_of_date:"Reporting date unavailable"),b.source
        ])));
    }
    if(d.episodes.length)overview.append(section("Episodes in the catalog",d.episodes.map(e=>[e.name,"S"+e.season_no+" · E"+e.episode_no])));
    if(!overview.children.length)overview.append(el("p","More information will appear as the catalog is updated.","muted"));
    renderProgress();renderReviews();
}
$("detail-save").onclick=()=>{
    if(state.active.watch_status) {
        selectTab("progress");
        $("tab-progress").focus();
        $("tab-progress").scrollIntoView({block:"nearest"});
        return;
    }
    return busy($("detail-save"),()=>toggleWatch(state.active));
};
function renderProgress() {
    const panel=$("panel-progress");panel.replaceChildren();
    if(!state.user) {panel.append(el("p","Sign in to track your viewing."),button("Sign in",()=>showAccount("login"),"gold"));return;}
    const title=state.active,form=el("form","","form-stack");
    field(form,"Watch status","status","text",title.watch_status||"Plan to Watch",["Plan to Watch","Watching","Completed","Dropped"].map(s=>[s,s]));
    if(title.format==="Series")field(form,"Last watched episode","last_episode_id","text",title.last_episode_id||"",[
        ["","No episode selected"],...state.detail.episodes.map(e=>[e.episode_id,"S"+e.season_no+" E"+e.episode_no+" · "+e.name])
    ]);
    const {error,submit}=formFooter(form,"Save progress");
    form.onsubmit=async event=>{
        event.preventDefault();setPending(submit,true);
        const values=Object.fromEntries(new FormData(form));
        values.last_episode_id=values.last_episode_id?Number(values.last_episode_id):null;
        try {await api("watchlist/"+title.title_id,"PUT",values);await refreshCatalog();notify("Progress saved.");}
        catch(problem){error.textContent=problem.message;}
        finally{setPending(submit,false);}
    };
    if(title.watch_status) {
        const remove=button("Remove from watchlist",()=>busy(remove,()=>toggleWatch(state.active)),"text-button danger");
        form.append(remove);
    }
    panel.append(form);
}
function reviewCard(review) {
    const card=el("article","","review-card");
    card.append(el("h3",review.username||review.title_name),el("p","★ "+review.rating+" / 10","review-score"),el("p",review.comment||"Rating only."));
    return card;
}
function renderReviews() {
    const panel=$("panel-reviews");panel.replaceChildren();
    const own=state.detail.reviews.find(r=>r.user_id===state.user?.user_id);
    if(state.user) {
        const form=el("form","","form-stack");
        form.append(el("h3",own?"Your review":"Leave a review"));
        field(form,"Rating","rating","text",own?.rating||8,Array.from({length:10},(_,i)=>[i+1,(i+1)+" / 10"]));
        field(form,"Your thoughts (optional)","comment","textarea",own?.comment||"").maxLength=3000;
        const {error,submit}=formFooter(form,own?"Update review":"Publish review");
        form.onsubmit=async event=>{
            event.preventDefault();setPending(submit,true);
            const values=Object.fromEntries(new FormData(form));values.rating=Number(values.rating);
            try {
                await api("reviews/"+state.active.title_id,own?"PATCH":"POST",values);
                await reloadReviews();notify("Your review is saved.");
            } catch(problem){error.textContent=problem.message;}
            finally{setPending(submit,false);}
        };
        if(own)form.append(button("Delete my review",async()=>{
            if(!await confirmRemoval("Your review and rating will be removed."))return;
            await busy(submit,async()=>{await api("reviews/"+state.active.title_id,"DELETE");await reloadReviews();notify("Review removed.");});
        },"text-button"));
        panel.append(form);
    } else panel.append(button("Sign in to review",()=>showAccount("login"),"gold"));
    const list=el("div","","reviews-list");
    for(const review of state.detail.reviews) list.append(reviewCard(review));
    if(!state.detail.reviews.length)list.append(el("p","Be the first to share your thoughts.","muted"));
    panel.append(list);
}
async function reloadReviews() {
    const id=state.active.title_id;
    await refreshCatalog();state.detail=await api("titles/"+id);renderDetail();
}
async function showHistory() {
    const request=viewRequest;
    const reviews=await api("reviews");
    if(request!==viewRequest||state.view!=="reviews") return;
    const list=$("review-history");list.replaceChildren();
    for(const review of reviews) {
        const card=reviewCard({...review,username:review.title_name});
        card.append(button("Edit review",async()=>{await showDetails(state.titles.find(t=>t.title_id===review.title_id));selectTab("reviews");}));
        list.append(card);
    }
    if(!reviews.length)list.append(el("p","Your reviews will appear here after you rate a title.","empty"));
    $("result-count").textContent=reviews.length+" reviews";
}
const resources={
    titles:{key:"title_id",fields:{name:"text",format:["Movie","Series"],is_anime:"checkbox",release_year:"number",synopsis:"textarea",runtime_min:"number",age_rating:"text",status:["Released","Ongoing","Upcoming"]},required:["name","format","status"],display:["name","format","release_year"]},
    episodes:{key:"episode_id",fields:{title_id:"title",season_no:"number",episode_no:"number",name:"text",duration_min:"number",air_date:"date"},required:["title_id","season_no","episode_no","name"],display:["title_id","season_no","episode_no","name"]},
    genres:{key:"genre_id",fields:{genre_name:"text"},required:["genre_name"],display:["genre_name"]},
    people:{key:"person_id",fields:{name:"text",birth_date:"date",nationality:"text"},required:["name"],display:["name","nationality"]},
    credits:{key:"credit_id",fields:{title_id:"title",person_id:"person",role_type:"text",character_name:"text"},required:["title_id","person_id","role_type"],display:["title_id","person_id","role_type","character_name"]},
    "box-office":{key:"box_office_id",fields:{title_id:"movie",region:"text",gross_amount:"number",currency:"text",as_of_date:"date",source:"url"},required:["title_id","region","gross_amount","currency","source"],display:["title_id","region","gross_amount","currency"]},
    users:{key:"user_id",fields:{username:"text",email:"email",country:"text"},required:["username","email"],display:["username","email","role"]},
    reviews:{key:"review_id",fields:{},required:[],display:["title_id","user_id","rating","comment"]}
};
const labels={title_id:"Title",person_id:"Person",role_type:"Role",is_anime:"Anime",runtime_min:"Runtime (minutes)",as_of_date:"Reporting date (if known)",gross_amount:"Gross amount",air_date:"Air date",birth_date:"Birth date",character_name:"Character",genre_name:"Genre",release_year:"Release year",season_no:"Season",episode_no:"Episode",duration_min:"Duration (minutes)",age_rating:"Age rating"};
function labelFor(name){return labels[name]||name.replaceAll("_"," ").replace(/^./,s=>s.toUpperCase());}
async function loadAdmin() {
    const name=$("admin-resource").value,definition=resources[name];
    const request=++adminRequest;
    const records=await api("admin/"+name);
    if(request!==adminRequest||state.view!=="admin"||(pendingView&&pendingView!=="admin")) return;
    state.adminRows=records;
    $("admin-add").hidden=["users","reviews"].includes(name);
    $("result-count").textContent=state.adminRows.length+" records";
    const header=el("tr");
    for(const column of definition.display)header.append(el("th",labelFor(column)));
    header.append(el("th","Actions"));
    $("admin-head").replaceChildren(header);
    const rows=[];
    for(const record of state.adminRows) {
        const row=el("tr");
        for(const column of definition.display) {
            let value=record[column]??"—";
            if(column==="title_id")value=state.titles.find(t=>t.title_id===value)?.name||value;
            row.append(el("td",String(value)));
        }
        const actions=el("td","","table-actions");
        if(name!=="reviews")actions.append(button("Edit",()=>editRecord(record),"text-button"));
        if(name==="titles")actions.append(button("Genres",()=>editGenres(record),"text-button"));
        if(name!=="users"||record.role!=="Admin") actions.append(button("Remove",async event=>{
            if(!await confirmRemoval("Remove this "+name.replace(/s$/,"")+" record? Related records may also be removed."))return;
            await busy(event.currentTarget,async()=>{
                await api("admin/"+name+"/"+record[definition.key],"DELETE");
                await refreshCatalog();await loadAdmin();notify("Record removed.");
            });
        },"text-button danger"));
        row.append(actions);rows.push(row);
    }
    $("admin-rows").replaceChildren(...rows);
}
$("admin-resource").onchange=()=>loadAdmin().catch(error=>notify(error.message));
$("admin-add").onclick=()=>editRecord();
async function editRecord(record) {
    const resource=$("admin-resource").value,definition=resources[resource],form=$("editor-form");
    $("editor-heading").textContent=(record?"Edit ":"Add ")+resource.replace(/s$/,"").replace("-"," ");
    form.replaceChildren();
    let people=[];
    try {if(resource==="credits")people=await api("admin/people");}
    catch(error){notify(error.message);return;}
    for(const [name,type] of Object.entries(definition.fields)) {
        let options;
        if(Array.isArray(type))options=type.map(value=>[value,value]);
        if(type==="title"||type==="movie")options=state.titles.filter(t=>type!=="movie"||t.format==="Movie").map(t=>[t.title_id,t.name]);
        if(type==="person")options=people.map(p=>[p.person_id,p.name]);
        const input=field(form,labelFor(name),name,options?"text":type,record?.[name]??(name==="currency"?"USD":options?.[0]?.[0]??""),options);
        input.required=definition.required.includes(name);
        if(type==="checkbox")input.checked=Boolean(record?.[name]);
        if(type==="number")input.step=name==="gross_amount"?"0.01":"1";
        if(type==="date"&&record?.[name])input.value=new Date(record[name]).toISOString().slice(0,10);
    }
    const {error,submit}=formFooter(form,record?"Save changes":"Create record");
    form.onsubmit=async event=>{
        event.preventDefault();setPending(submit,true);
        const values=Object.fromEntries(new FormData(form));
        for(const [name,type] of Object.entries(definition.fields)) {
            if(type==="checkbox")values[name]=form.elements[name].checked;
            else if(values[name]==="")values[name]=null;
            else if(["number","title","movie","person"].includes(type))values[name]=Number(values[name]);
        }
        try {
            await api("admin/"+resource+(record?"/"+record[definition.key]:""),record?"PATCH":"POST",values);
            await refreshCatalog();await loadAdmin();await closeDialog($("editor"));notify("Record saved.");
        }catch(problem){error.textContent=problem.message;}
        finally{setPending(submit,false);}
    };
    openDialog($("editor"));
}
async function editGenres(record) {
    try {
        const genres=await api("admin/genres"),title=state.titles.find(t=>t.title_id===record.title_id),form=$("editor-form");
        $("editor-heading").textContent="Genres for "+title.name;form.replaceChildren();
        for(const genre of genres) {
            const input=field(form,genre.genre_name,"genre_ids","checkbox",genre.genre_id);
            input.checked=title.genres.includes(genre.genre_name);
        }
        const {error,submit}=formFooter(form,"Save genres");
        form.onsubmit=async event=>{
            event.preventDefault();setPending(submit,true);
            try {
                const genre_ids=new FormData(form).getAll("genre_ids").map(Number);
                await api("admin/title-genres/"+title.title_id,"PUT",{genre_ids});
                await refreshCatalog();await closeDialog($("editor"));notify("Genres updated.");
            }catch(problem){error.textContent=problem.message;}
            finally{setPending(submit,false);}
        };
        openDialog($("editor"));
    }catch(error){notify(error.message);}
}
async function boot() {
    $("empty").hidden=true;
    skeleton($("view-loading"),true);
    try {
        await loadSession();await refreshCatalog();
        const featured=state.titles.find(t=>t.name==="Inception")||state.titles[0];
        $("hero").hidden=!featured;
        if(featured) {
            artwork($("hero-art"),featured,true);
            $("featured-title").textContent=featured.name;
            $("featured-meta").textContent=[featured.release_year,type(featured),...featured.genres].filter(Boolean).join(" · ");
            $("featured-description").textContent=featured.synopsis||"";
            $("featured-description").hidden=!featured.synopsis;
            $("featured-button").disabled=false;
            $("featured-button").onclick=()=>showDetails(state.titles.find(t=>t.title_id===featured.title_id));
            $("hero-art").disabled=false;
            $("hero-art").setAttribute("aria-label","View details for "+featured.name);
            $("hero-art").onclick=$("featured-button").onclick;
        }
    }catch(error) {
        $("hero").hidden=true;$("result-count").textContent="Unavailable";
        $("empty").hidden=false;$("empty").textContent=error.message;
        $("empty").append(button("Try again",boot));
    } finally {
        skeleton($("view-loading"),false);
    }
}
boot();
