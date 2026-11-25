"use strict";
const $ = id => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const state = {user:null, csrf:"", titles:[], view:"catalog", filter:"all", active:null, detail:null, accountMode:"login", adminRows:[]};
const cards = new Map();
let detailRequest;
let toastTimer;
let searchTimer;
let viewRequest=0;
let adminRequest=0;
const motion = {duration:240,ease:[.22,1,.36,1]};
const animations=new Map();
const enter=[{opacity:.65,transform:"translateY(6px)"},{opacity:1,transform:"none"}];
const fadeIn=[{opacity:.72},{opacity:1}];
const topbar=document.querySelector(".topbar");
new ResizeObserver(()=>{
    document.documentElement.style.setProperty("--topbar-height",topbar.offsetHeight+"px");
}).observe(topbar);
const shelfReveal=new IntersectionObserver(entries=>{
    for(const entry of entries) {
        if(!entry.isIntersecting) continue;
        shelfReveal.unobserve(entry.target);
        animate(entry.target,enter,{duration:260});
    }
},{threshold:.15});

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
function skeleton(target,loading,template="loading-template") {
    target.replaceChildren(...(loading?[$(template).content.cloneNode(true)]:[]));
}
function openDialog(dialog) {
    dialog.returnFocus=document.activeElement;
    dialog.showModal();
    document.documentElement.classList.add("modal-open");
    animate(dialog,[{opacity:.15,transform:"translateY(12px) scale(.99)"},{opacity:1,transform:"none"}],{duration:245});
}
async function closeDialog(dialog) {
    if(!dialog.open||dialog.dataset.closing) return;
    dialog.dataset.closing="true";
    const style=getComputedStyle(dialog);
    const from={opacity:style.opacity,transform:style.transform};
    const animation=animate(dialog,[from,{opacity:0,transform:"translateY(8px) scale(.995)"}],{duration:165,ease:[.4,0,.85,.6],hold:true});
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
    const dialog=$("confirmation");
    openDialog(dialog);
    return new Promise(resolve=>{
        let approved=false;
        dialog.addEventListener("close",()=>resolve(approved),{once:true});
        $("confirm-cancel").onclick=()=>closeDialog(dialog);
        $("confirm-yes").onclick=()=>{
            if(dialog.dataset.closing) return;
            approved=true;
            closeDialog(dialog);
        };
    });
}
function artwork(frame,title,eager=false,onReady) {
    frame.classList.remove("art-ready");
    frame.replaceChildren(el("span",title.name));
    const source=window.screenShelfArtwork[title.title_id]||window.screenShelfArtwork[title.name];
    if(!source) {onReady?.();return;}
    const image=new Image();
    image.alt=title.name+" promotional poster";
    image.loading=eager?"eager":"lazy";
    image.decoding="async";
    image.referrerPolicy="no-referrer";
    const ready=()=>{
        if(image.parentElement!==frame) return;
        image.onload=null;
        image.onerror=null;
        if(image.naturalWidth>0&&image.naturalWidth<image.naturalHeight) {
            frame.classList.add("art-ready");
            image.dataset.dimensions=image.naturalWidth+"×"+image.naturalHeight;
        } else image.remove();
        onReady?.();
    };
    image.onload=ready;
    image.onerror=ready;
    image.src=source.url;
    frame.append(image);
    if(image.complete) ready();
}
function type(title) {return (title.is_anime?"Anime · ":"")+title.format;}
function rating(title) {return title.avg_rating?"★ "+Number(title.avg_rating).toFixed(1)+" / 10":"No ratings yet";}
async function loadSession() {
    const result=await api("session");
    state.user=result.user;state.csrf=result.csrf;
    $("account-button").textContent=state.user?state.user.username:"Sign in";
    $("admin-nav").hidden=state.user?.role!=="Admin";
}
let catalogPage=1;
let catalogRequest;
let personFilter;
let genreFilter;
let watchStatus;
let showAllTitles=false;
const browsingContexts=new Map();
const resultsGrid=el("div","","gallery results-grid");
const catalogParameters=["category","genre","q","sort","page","person","mode"];
function readCatalogLocation() {
    const params=new URLSearchParams(location.search);
    const category=params.get("category");
    state.filter=["movies","series","anime"].includes(category)?category:"all";
    genreFilter=params.get("genre")?.slice(0,150)||null;
    $("search").value=(params.get("q")||"").slice(0,150);
    const sort=params.get("sort");
    $("sort").value=["new","rating"].includes(sort)?sort:"name";
    catalogPage=Math.max(1,Math.min(10000,Math.trunc(Number(params.get("page")))||1));
    const person=params.get("person");
    personFilter=person&&/^-?\d+$/.test(person)?person:null;
    showAllTitles=params.get("mode")==="all";
    updateCategoryControls();
}
function updateCatalogLocation(method) {
    if(state.view!=="catalog") return;
    const url=new URL(location.href);
    for(const key of catalogParameters) url.searchParams.delete(key);
    const filters={
        category:state.filter==="all"?"":state.filter,
        genre:genreFilter,q:$("search").value.trim(),
        sort:$("sort").value==="name"?"":$("sort").value,
        person:personFilter,mode:showAllTitles?"all":"",
        page:catalogPage>1?catalogPage:null
    };
    for(const [key,value] of Object.entries(filters)) if(value) url.searchParams.set(key,value);
    if(url.href!==location.href) history[method](history.state,"",url.href);
}
window.addEventListener("popstate",()=>{
    if(state.view!=="catalog") return;
    clearTimeout(searchTimer);
    readCatalogLocation();
    requestCatalog();
});
function updateCategoryControls() {
    for(const control of document.querySelectorAll("[data-filter]")) {
        control.setAttribute("aria-pressed",String(control.dataset.filter===state.filter));
    }
}
function resetFilters() {
    state.filter="all";
    personFilter=null;
    genreFilter=null;
    watchStatus=null;
    catalogPage=1;
    $("search").value="";
    $("sort").value="name";
    updateCategoryControls();
    $("search").focus({preventScroll:true});
    requestCatalog("pushState");
}
async function refreshCatalog(landing) {
    if(state.active) {
        const id=state.active.title_id;
        const detail=await api("titles/"+id);
        if(state.active?.title_id===id) {state.active=detail.title;state.detail=detail;}
    }
    if(!["catalog","watchlist"].includes(state.view)) return;
    catalogRequest?.abort();
    const controller=new AbortController();
    catalogRequest=controller;
    const params=new URLSearchParams({q:personFilter?"":$("search").value, category:state.filter,
        sort:$("sort").value,page:catalogPage,watchlist:state.view==="watchlist"?"1":"0"});
    if(personFilter) params.set("person",personFilter);
    if(genreFilter) params.set("genre",genreFilter);
    if(watchStatus&&state.view==="watchlist") params.set("status",watchStatus);
    const browseMode=state.view==="catalog"&&!personFilter&&!genreFilter&&!$("search").value.trim()&&$("sort").value==="name";
    $("active-genre").hidden=!genreFilter;
    $("active-genre-name").textContent=genreFilter||"";
    if(browseMode&&!showAllTitles) params.set("shelves","1");
    $("browse-mode").hidden=!browseMode;
    $("browse-mode").textContent=showAllTitles?"Browse by genre":"View all titles";
    const gallery=$("gallery");
    gallery.setAttribute("aria-busy","true");
    try {
        const result=await api("catalog?"+params,"GET",undefined,controller.signal);
        const landed=landing&&await landing;
        if(controller.signal.aborted||catalogRequest!==controller||gallery.hidden) return;
        const pages=Math.max(1,Math.ceil(result.total/result.page_size));
        if(catalogPage>pages) {
            catalogPage=pages;
            updateCatalogLocation("replaceState");
            return await refreshCatalog();
        }
        state.titles=result.shelves.length?result.shelves:result.items;
        $("watch-count").textContent=result.dashboard.reduce((sum,row)=>sum+row.total,0)||"";
        $("watch-summary").hidden=state.view!=="watchlist";
        const focusedStatus=document.activeElement?.dataset.watchStatus;
        $("watch-summary").replaceChildren(...["All statuses","Plan to Watch","Watching","Completed","Dropped"].map(status=>{
            const selected=status==="All statuses"?null:status;
            const total=selected?result.dashboard.find(row=>row.status===status)?.total||0:
                result.dashboard.reduce((sum,row)=>sum+row.total,0);
            const control=button(status+" · "+total,()=>{
                watchStatus=selected;catalogPage=1;requestCatalog();
            });
            control.dataset.watchStatus=status;
            control.setAttribute("aria-pressed",String((watchStatus||null)===selected));
            if(focusedStatus===status) requestAnimationFrame(()=>control.focus({preventScroll:true}));
            return control;
        }));
        renderCards();
        skeleton($("view-loading"),false);
        $("result-count").textContent=result.total+(result.total===1?" title":" titles");
        $("catalog-pages").hidden=pages===1||result.shelves.length>0;
        $("page-label").textContent="Page "+catalogPage+" of "+pages;
        $("page-prev").disabled=catalogPage===1;
        $("page-next").disabled=catalogPage>=pages;
        if(landed) $("library").scrollIntoView({block:"start",behavior:"instant"});
    } catch(error) {
        if(error.name!=="AbortError") throw error;
    } finally {
        if(catalogRequest===controller) gallery.removeAttribute("aria-busy");
    }
}
function requestCatalog(historyMethod,landing) {
    clearTimeout(searchTimer);
    if(historyMethod) updateCatalogLocation(historyMethod);
    refreshCatalog(landing).catch(error=>notify(error.message));
}
let cancelCatalogScroll;
function scrollToCatalog({focus=true,wait=false}={}) {
    cancelCatalogScroll?.();
    const library=$("library");
    if(focus) library.focus({preventScroll:true});
    const margin=parseFloat(getComputedStyle(library).scrollMarginTop)||0;
    const root=document.scrollingElement;
    const target=window.scrollY+library.getBoundingClientRect().top-margin;
    const destination=Math.max(0,Math.min(target,root.scrollHeight-root.clientHeight));
    const willScroll=!reduced.matches&&Math.abs(destination-window.scrollY)>2;
    if(!wait||!willScroll||!window.Motion) {
        window.scrollTo({top:destination,behavior:willScroll&&!wait?"smooth":"instant"});
        return wait?Promise.resolve(true):null;
    }
    return new Promise(resolve=>{
        const finish=landed=>{
            window.removeEventListener("wheel",interrupt);
            window.removeEventListener("touchstart",interrupt);
            reduced.removeEventListener("change",finishReduced);
            cancelCatalogScroll=null;
            resolve(landed);
        };
        const interrupt=()=>{animation.stop();finish(false);};
        const finishReduced=()=>{
            animation.stop();
            window.scrollTo({top:destination,behavior:"instant"});
            finish(true);
        };
        const animation=window.Motion.animate(window.scrollY,destination,{
            duration:Math.min(.54,.31+Math.abs(destination-window.scrollY)/15000),
            ease:[.32,.1,.26,1],
            onUpdate:top=>window.scrollTo({top,behavior:"instant"}),
            onComplete:()=>finish(true)
        });
        cancelCatalogScroll=interrupt;
        window.addEventListener("wheel",interrupt,{passive:true});
        window.addEventListener("touchstart",interrupt,{passive:true});
        reduced.addEventListener("change",finishReduced);
    });
}
document.querySelectorAll('a[href="#library"]').forEach(link=>{
    link.addEventListener("click",event=>{
        if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey) return;
        event.preventDefault();
        if(location.hash!=="#library") history.pushState(history.state,"","#library");
        scrollToCatalog();
    });
});
function changePage(delta) {
    catalogPage+=delta;
    requestCatalog("pushState",scrollToCatalog({wait:true}));
}
$("page-prev").onclick=()=>changePage(-1);
$("page-next").onclick=()=>changePage(1);
$("clear-genre").onclick=()=>{
    genreFilter=null;
    catalogPage=1;
    $("search").focus({preventScroll:true});
    requestCatalog("pushState");
};
$("browse-mode").onclick=()=>{
    showAllTitles=!showAllTitles;
    catalogPage=1;
    requestCatalog("pushState");
};
function requireAccount(reason) {
    if(state.user) return true;
    showAccount("login",reason);
    return false;
}
function updateCard(card,title) {
    card.titleData=title;
    card.querySelector(".title-button").textContent=title.name;
    card.querySelector(".card-type").textContent=type(title);
    card.querySelector(".card-meta").textContent=title.release_year||"";
    const score=card.querySelector(".card-rating");
    score.textContent=title.watch_status||(title.avg_rating?"★ "+Number(title.avg_rating).toFixed(1):"");
    score.hidden=!score.textContent;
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
    const facts=el("div","","card-facts");
    facts.append(el("p","","card-meta"),el("p","","card-rating"));
    copy.append(el("p","","card-type"),heading,facts);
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

function createShelf(heading, genre) {
    const shelf=el("div","","gallery shelf-grid");
    const controls=el("div","","shelf-controls");
    const previous=button("‹",()=>move(-1),"shelf-arrow");
    const next=button("›",()=>move(1),"shelf-arrow");
    previous.setAttribute("aria-label","Scroll "+genre+" left");
    next.setAttribute("aria-label","Scroll "+genre+" right");
    function move(direction) {
        const control=direction<0?previous:next;
        if(control.getAttribute("aria-disabled")==="true") return;
        const card=shelf.firstElementChild;
        if(!card) return;
        const gap=parseFloat(getComputedStyle(shelf).columnGap)||0;
        const step=card.offsetWidth+gap;
        const count=Math.max(1,Math.floor((shelf.clientWidth+gap)/step));
        shelf.scrollBy({left:direction*count*step,behavior:reduced.matches?"instant":"smooth"});
    }
    function sync() {
        const end=shelf.scrollWidth-shelf.clientWidth;
        controls.hidden=end<2;
        previous.setAttribute("aria-disabled",String(shelf.scrollLeft<2));
        next.setAttribute("aria-disabled",String(shelf.scrollLeft>=end-2));
    }
    shelf.addEventListener("scroll",sync,{passive:true});
    new ResizeObserver(sync).observe(shelf);
    controls.append(previous,next);
    heading.append(controls);
    return shelf;
}

function placeCards(container, next) {
    const selected=new Set(next);
    for(const child of [...container.children]) if(!selected.has(child)) child.remove();
    next.forEach((child,index)=>{
        if(container.children[index]!==child) container.insertBefore(child,container.children[index]||null);
    });
}

function renderCards() {
    const matches=state.titles;
    const gallery=$("gallery");
    const previous=gallery.querySelector(".card")?.titleData;
    const sections=[];
    const hasShelves=matches.some(title=>title.shelf_genre);
    if(!hasShelves) {
        placeCards(resultsGrid,matches.map(makeCard));
        sections.push(resultsGrid);
    }
    for(const [key,label] of hasShelves?Object.entries(categoryLabels):[]) {
        const genres=new Map();
        for(const title of matches.filter(title=>category(title)===key)) {
            const genre=title.shelf_genre;
            if(!genres.has(genre)) genres.set(genre,[]);
            const card=makeCard(title);
            genres.get(genre).push(card);
        }
        if(!genres.size) continue;
        if(!catalogSections.has(key)) {
            const section=el("section","","catalog-category");
            section.append(el("h3",label));
            catalogSections.set(key,{section,rows:new Map()});
        }
        const {section,rows}=catalogSections.get(key);
        const shown=[section.firstElementChild];
        for(const genre of genres.keys()) {
            if(!rows.has(genre)) {
                const row=el("section","","genre-row");
                const heading=el("header","","shelf-heading");
                const more=button("See all "+genre,()=>{
                    genreFilter=genre;
                    state.filter=key;
                    updateCategoryControls();
                    catalogPage=1;
                    requestCatalog("pushState",scrollToCatalog({wait:true}));
                },"text-button shelf-more");
                heading.append(el("h4",genre),more);
                row.append(heading,createShelf(heading,genre));
                shelfReveal.observe(row.lastElementChild);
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
    if(!hasShelves&&previous&&previous.title_id!==matches[0]?.title_id) animate(resultsGrid,fadeIn,{duration:185});
    $("empty").hidden=matches.length>0;
    if(!matches.length) {
        const emptyWatchlist=state.view==="watchlist"&&!watchStatus&&!$("search").value.trim()&&state.filter==="all";
        $("empty").textContent=emptyWatchlist?"Your watchlist is empty.":"No titles match your filters.";
        $("empty").append(emptyWatchlist
            ?button("Discover titles",()=>setView("catalog"))
            :button("Reset filters",resetFilters));
    }
}
async function toggleWatch(title) {
    if(!requireAccount("Sign in to save "+title.name+" to your watchlist.")) return;
    const removing=Boolean(title.watch_status);
    await api("watchlist/"+title.title_id,removing?"DELETE":"PUT",removing?undefined:{status:"Plan to Watch",last_episode_id:null});
    await refreshCatalog();
    if(state.active?.title_id===title.title_id) renderDetail();
    notify(removing?"Removed from your watchlist.":"Added to your watchlist.");
}
async function setView(view) {
    if(view!=="catalog"&&!requireAccount(view==="reviews"?"Sign in to see your reviews.":"Sign in to see your watchlist.")) return;
    if(view===state.view) return;
    const request=++viewRequest;
    browsingContexts.set(state.view,{filter:state.filter,catalogPage,personFilter,genreFilter,watchStatus,
        query:$("search").value,sort:$("sort").value,scroll:window.scrollY});
    state.view=view;
    catalogRequest?.abort();
    clearTimeout(searchTimer);
    const context=browsingContexts.get(view);
    catalogPage=context?.catalogPage||1;
    personFilter=context?.personFilter;
    genreFilter=context?.genreFilter;
    watchStatus=context?.watchStatus;
    state.filter=context?.filter||"all";
    $("search").value=context?.query||"";
    $("sort").value=context?.sort||"name";
    updateCategoryControls();
    for(const control of document.querySelectorAll("[data-view]")) control.setAttribute("aria-pressed",String(control.dataset.view===view));
    $("hero").hidden=view!=="catalog"||!$("featured-title").textContent;
    $("library-heading").textContent={catalog:"Browse catalog",watchlist:"Your watchlist",reviews:"Your reviews",admin:"Catalog workspace"}[view];
    $("catalog-tools").hidden=!["catalog","watchlist"].includes(view);
    $("catalog-tools").dataset.catalogView=view;
    $("gallery").hidden=$("catalog-tools").hidden;
    $("catalog-pages").hidden=true;
    $("watch-summary").hidden=true;
    $("active-genre").hidden=true;
    $("review-history").hidden=view!=="reviews";
    $("admin-workspace").hidden=view!=="admin";
    $("empty").hidden=true;
    $("result-count").textContent="Loading…";
    if(view==="reviews") $("review-history").replaceChildren();
    if(view==="admin") $("admin-rows").replaceChildren();
    $("gallery").replaceChildren();
    skeleton($("view-loading"),true,$("catalog-tools").hidden?"loading-template":"catalog-loading-template");
    if(!context) window.scrollTo({top:0,behavior:"instant"});
    try {
        if(view==="reviews") await showHistory();
        else if(view==="admin") await loadAdmin();
        else await refreshCatalog();
    } catch(error){
        if(request===viewRequest) {$("result-count").textContent="Unavailable";notify(error.message);}
    } finally {
        if(request===viewRequest) {
            skeleton($("view-loading"),false);
            if(context) window.scrollTo({top:context.scroll,behavior:"instant"});
            if(view==="reviews"||view==="admin") animate($(view==="reviews"?"review-history":"admin-workspace"),fadeIn);
        }
    }
}
for(const control of document.querySelectorAll("[data-view]")) control.onclick=()=>setView(control.dataset.view);
for(const control of document.querySelectorAll("[data-filter]")) control.onclick=()=>{
    genreFilter=null;
    state.filter=control.dataset.filter;
    updateCategoryControls();
    catalogPage=1;
    requestCatalog("pushState");
};
$("search").oninput=()=>{
    personFilter=null;
    catalogPage=1;
    clearTimeout(searchTimer);
    searchTimer=setTimeout(()=>requestCatalog("replaceState"),200);
};
$("sort").onchange=()=>{catalogPage=1;requestCatalog("pushState");};
function focusSearch() {
    $("search").focus({preventScroll:true});
    scrollToCatalog({focus:false});
}
$("catalog-search-button").onclick=async()=>{
    await setView("catalog");
    focusSearch();
};
document.addEventListener("keydown",async event=>{
    if(event.key==="/"&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!document.querySelector("dialog[open]")
        &&!event.target.closest("input,textarea,select,[contenteditable]")) {
        event.preventDefault();
        if($("catalog-tools").hidden) await setView("catalog");
        focusSearch();
    }
});

function showAccount(mode,reason="") {
    state.accountMode=mode;
    const profile=mode==="profile",register=mode==="register";
    const dialog=$("account");
    $("account-heading").textContent=profile?"Your account.":register?"Make it yours.":"Welcome back.";
    $("account-context").textContent=reason;
    $("account-context").hidden=!reason;
    $("username-label").hidden=!profile&&!register;
    $("country-label").hidden=!profile;
    $("email-label").hidden=profile;
    $("password-label").hidden=profile;
    const form=$("account-form");
    const email=dialog.open?form.elements.email.value:"";
    form.reset();
    form.elements.email.value=email;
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
    if(!dialog.open) openDialog(dialog);
    (profile||register?form.elements.username:form.elements.email).focus({preventScroll:true});
}
$("account-button").onclick=()=>showAccount(state.user?"profile":"login");
$("account-switch").onclick=()=>showAccount(state.accountMode==="login"?"register":"login",$("account-context").textContent);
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
    browsingContexts.delete("watchlist");
    browsingContexts.delete("reviews");
    browsingContexts.delete("admin");
    if(state.active) renderDetail();
    notify("Signed out.");
});

async function showDetails(title,prefetched) {
    state.active=title;state.detail=null;
    $("detail-heading").textContent=title.name;
    const runtime=title.runtime_min ? (title.format==="Movie" ? title.runtime_min+" min" : title.runtime_min+" min per episode") : "";
    $("detail-meta").textContent=[type(title),title.release_year,runtime,title.age_rating].filter(Boolean).join(" · ");
    $("detail-rating").textContent=rating(title);
    $("detail-synopsis").textContent=title.synopsis||"";
    artwork($("detail-poster"),title,true);
    const source=window.screenShelfArtwork[title.title_id]||window.screenShelfArtwork[title.name];
    $("poster-source").hidden=!source;
    if(source) $("poster-source").href=source.source||source.url;
    skeleton($("detail-overview"),true);
    $("detail-related").hidden=true;
    $("related-grid").replaceChildren();
    skeleton($("panel-progress"),true);
    skeleton($("panel-reviews"),true);
    $("detail-save").disabled=true;
    selectTab("overview",false);
    const dialog=$("details");
    if(!dialog.open) openDialog(dialog);
    else {
        dialog.scrollTop=0;
        dialog.querySelector(".close-button").focus({preventScroll:true});
        animate(dialog.querySelector(".detail-header"),fadeIn,{duration:210});
    }
    $("detail-share").textContent="Copy link";
    $("detail-share-url").hidden=true;
    detailRequest?.abort();
    detailRequest=new AbortController();
    const signal=detailRequest.signal;
    try {
        const details=prefetched||await api("titles/"+title.title_id,"GET",undefined,signal);
        if(signal.aborted) return;
        state.active=details.title;state.detail=details;renderDetail();
        showRelated(details.title,signal).catch(()=>{});
    } catch(error) {
        if(signal.aborted) return;
        for(const id of ["detail-overview","panel-progress","panel-reviews"]) $(id).textContent=error.message;
    }
}
$("details").addEventListener("close",()=>{detailRequest?.abort();state.active=null;state.detail=null;});
async function showRelated(title,signal) {
    const genre=title.genres[0];
    if(!genre) return;
    const params=new URLSearchParams({category:category(title),genre,sort:"new"});
    const result=await api("catalog?"+params,"GET",undefined,signal);
    if(signal.aborted) return;
    const related=result.items.filter(item=>item.title_id!==title.title_id).slice(0,4);
    if(!related.length) return;
    $("related-heading").textContent="More in "+genre;
    $("related-grid").replaceChildren(...related.map(item=>{
        const card=button("",()=>showDetails(item),"related-card");
        const poster=el("span","","poster");
        poster.setAttribute("aria-hidden","true");
        artwork(poster,item);
        card.append(poster,el("strong",item.name));
        return card;
    }));
    $("detail-related").hidden=false;
}
$("detail-share").onclick=async()=>{
    const id=state.active?.title_id;
    if(id==null) return;
    const url=new URL("/",location.href);
    url.searchParams.set("title",id);
    try {
        await navigator.clipboard.writeText(url.href);
        if(state.active?.title_id===id) {
            $("detail-share").textContent="Link copied";
            notify("Title link copied.");
        }
    } catch {
        if(state.active?.title_id!==id) return;
        const field=$("detail-share-url");
        field.hidden=false;
        field.value=url.href;
        field.focus({preventScroll:true});
        field.select();
    }
};
function selectTab(name,withMotion=true) {
    const panel=$("panel-"+name);
    if(withMotion&&!panel.hidden) return;
    const dialog=$("details");
    const headerHeight=dialog.querySelector(".detail-header").offsetHeight;
    const scrollTop=dialog.scrollTop;
    for(const tab of document.querySelectorAll("[data-tab]")) {
        const chosen=tab.dataset.tab===name;
        tab.setAttribute("aria-selected",String(chosen));
        tab.tabIndex=chosen?0:-1;
        const current=$("panel-"+tab.dataset.tab);
        if(!chosen) cancelMotion(current);
        current.hidden=!chosen;
    }
    if(withMotion) {
        if(scrollTop>headerHeight) dialog.scrollTop=headerHeight;
        animate(panel,fadeIn,{duration:170});
    }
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
        tabs[index].focus({preventScroll:true});selectTab(tabs[index].dataset.tab);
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
    const reviews=t.review_count+" "+(Number(t.review_count)===1?"review":"reviews");
    $("detail-rating").textContent=rating(t)+" · "+reviews;
    $("detail-save").disabled=false;
    $("detail-save").textContent=t.watch_status?"Manage progress":"＋ Add to watchlist";
    const overview=$("detail-overview");overview.replaceChildren();
    if(t.genres.length)overview.append(section("Genres",[[t.genres.join(" · "),""]]));
    const cast=d.credits.filter(credit=>credit.character_name);
    const crew=d.credits.filter(credit=>!credit.character_name);
    if(crew.length)overview.append(creditSection("Key crew",crew));
    if(cast.length)overview.append(creditSection("Cast",cast));
    if(d.box_office.length) {
        for(const currency of [...new Set(d.box_office.map(row=>row.currency))].sort()) {
            const rows=d.box_office.filter(row=>row.currency===currency)
                .sort((a,b)=>Number(b.gross_amount)-Number(a.gross_amount));
            overview.append(section("Reported box office · "+currency,rows.map(row=>{
                const date=new Date(row.as_of_date||row.retrieved_on)
                    .toLocaleDateString(undefined,{dateStyle:"medium",timeZone:"UTC"});
                const dateLabel=row.as_of_date?"As of "+date:"Retrieved "+date+" · Reporting date unavailable";
                const gross=Number(row.gross_amount).toLocaleString(undefined,{style:"currency",currency,currencyDisplay:"code"});
                return [row.region,gross+" · "+dateLabel,row.source];
            })));
        }
    }
    if(d.episodes.length)overview.append(section("Episodes in the catalog",d.episodes.map(e=>[e.name,"S"+e.season_no+" · E"+e.episode_no])));
    if(!overview.children.length)overview.append(el("p","More information will appear as the catalog is updated.","muted"));
    renderProgress();renderReviews();
}
function creditSection(label,credits) {
    const group=el("section","","detail-section");
    group.append(el("h3",label));
    for(const credit of credits) {
        const row=el("div","","detail-row");
        const link=button(credit.name,()=>openFilmography(credit).catch(error=>notify(error.message)),"text-button");
        link.setAttribute("aria-label","View filmography for "+credit.name);
        row.append(link,el("span",credit.character_name||credit.role_type,"muted"));
        group.append(row);
    }
    return group;
}
async function openFilmography(credit) {
    await closeDialog($("details"));
    await setView("catalog");
    state.filter="all";
    genreFilter=null;
    updateCategoryControls();
    personFilter=credit.person_id;
    $("search").value=credit.name;
    catalogPage=1;
    updateCatalogLocation("pushState");
    const landing=scrollToCatalog({focus:false,wait:true});
    $("search").focus({preventScroll:true});
    await refreshCatalog(landing);
}
$("detail-save").onclick=()=>{
    if(state.active.watch_status) {
        selectTab("progress");
        $("tab-progress").focus({preventScroll:true});
        const dialog=$("details");
        const tabTop=dialog.querySelector(".detail-header").offsetHeight;
        dialog.scrollTo({top:tabTop,behavior:reduced.matches?"instant":"smooth"});
        return;
    }
    return busy($("detail-save"),()=>toggleWatch(state.active));
};
function renderProgress() {
    const panel=$("panel-progress");panel.replaceChildren();
    if(!state.user) {panel.append(button("Sign in to track progress",()=>showAccount("login","Sign in to track your viewing."),"gold"));return;}
    const title=state.active,form=el("form","","form-stack");
    field(form,"Watch status","status","text",title.watch_status||"Plan to Watch",["Plan to Watch","Watching","Completed","Dropped"].map(s=>[s,s]));
    if(state.detail.episodes.length)field(form,"Last watched episode","last_episode_id","text",title.last_episode_id||"",[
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
        const ratings=Array.from({length:10},(_,i)=>[i+1,(i+1)+" / 10"]);
        const score=field(form,"Rating","rating","text",own?.rating||"",[["","Select a rating"],...ratings]);
        score.required=true;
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
    await refreshCatalog();
    if(state.active?.title_id===id) renderDetail();
}
async function showHistory() {
    const request=viewRequest;
    const reviews=await api("reviews");
    if(request!==viewRequest||state.view!=="reviews") return;
    const list=$("review-history");list.replaceChildren();
    for(const review of reviews) {
        const card=reviewCard({...review,username:review.title_name});
        const edit=button("Edit review",()=>busy(edit,async()=>{
            const result=await api("titles/"+review.title_id);
            await showDetails(result.title,result);
            selectTab("reviews");
        }));
        card.append(edit);
        list.append(card);
    }
    if(!reviews.length) {
        const empty=el("div","Your reviews will appear here after you rate a title.","empty");
        empty.append(button("Discover titles",()=>setView("catalog")));
        list.append(empty);
    }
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
    const [records,titles]=await Promise.all([api("admin/"+name),api("titles")]);
    if(request!==adminRequest||state.view!=="admin"||(pendingView&&pendingView!=="admin")) return;
    state.titles=titles;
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
function setupHeroMotion(hero) {
    const control=$("hero-motion");
    const pauseKey="screenshelf-ambient-motion-paused";
    let paused=false;
    try { paused=localStorage.getItem(pauseKey)==="true"; } catch {}
    function sync() {
        control.hidden=reduced.matches;
        control.textContent=paused?"Play motion":"Pause motion";
        hero.classList.toggle("motion-paused",paused||document.hidden);
    }
    control.addEventListener("click",()=>{
        paused=!paused;
        try { localStorage.setItem(pauseKey,String(paused)); } catch {}
        sync();
    });
    const observer=new IntersectionObserver(([entry])=>{
        hero.classList.toggle("is-in-view",entry.intersectionRatio>=0.25);
    },{threshold:0.25});
    observer.observe(hero);
    document.addEventListener("visibilitychange",sync);
    reduced.addEventListener("change",sync);
    hero.classList.add("has-ambient-motion");
    sync();
}
const featuredTitles=["Inception","Severance","Cowboy Bebop"];
let featuredSelection;
function showFeature(title) {
    if(featuredSelection===title.title_id) return;
    featuredSelection=title.title_id;
    const hero=$("hero");
    const poster=$("hero-art");
    const source=window.screenShelfArtwork[title.title_id]||window.screenShelfArtwork[title.name];
    const atmosphere=hero.querySelector(".hero-atmosphere");
    const cover=poster.firstElementChild.classList.contains("current")
        ?poster.lastElementChild:poster.firstElementChild;
    artwork(cover,title,true,()=>{
        if(featuredSelection!==title.title_id) return;
        for(const layer of poster.children) {
            layer.classList.toggle("current",layer===cover);
            layer.setAttribute("aria-hidden",String(layer!==cover));
        }
        const nextLayer=atmosphere.firstElementChild.classList.contains("current")
        ?atmosphere.lastElementChild:atmosphere.firstElementChild;
        nextLayer.style.backgroundImage=cover.classList.contains("art-ready")?"url("+JSON.stringify(source.url)+")":"none";
        for(const layer of atmosphere.children) layer.classList.toggle("current",layer===nextLayer);
        hero.dataset.category=category(title);
    });
    $("featured-title").textContent=title.name;
    $("featured-meta").textContent=[title.release_year,type(title),...title.genres.slice(0,2)].filter(Boolean).join(" · ");
    $("featured-description").textContent=title.synopsis||"";
    $("featured-description").hidden=!title.synopsis;
    $("featured-button").disabled=false;
    $("featured-button").onclick=()=>showDetails(title);
    poster.disabled=false;
    poster.setAttribute("aria-label","View details for "+title.name);
    poster.onclick=$("featured-button").onclick;
    const options=$("feature-options");
    const selected=[...options.children].findIndex(option=>option.dataset.titleId===String(title.title_id));
    options.style.setProperty("--feature-index",Math.max(0,selected));
    [...options.children].forEach((option,index)=>option.setAttribute("aria-pressed",String(index===selected)));
    animate(hero.querySelector(".hero-content"),fadeIn,{duration:200});
}
async function loadFeatured(catalogLoaded) {
    const results=await Promise.allSettled(featuredTitles.map(async name=>{
        const result=await api("catalog?"+new URLSearchParams({q:name}));
        return result.items.find(title=>title.name===name);
    }));
    const picks=results.flatMap(result=>result.status==="fulfilled"&&result.value?[result.value]:[]);
    if(!picks.length) {
        await catalogLoaded;
        if(state.titles.length) picks.push(state.titles[0]);
    }
    if(!picks.length) {$("hero").hidden=true;return;}
    const options=$("feature-options");
    options.style.setProperty("--feature-count",picks.length);
    options.replaceChildren(...picks.map((title,index)=>{
        const option=button("",()=>showFeature(title),"feature-option");
        option.dataset.titleId=title.title_id;
        const thumbnail=el("span","","feature-thumbnail poster");
        thumbnail.setAttribute("aria-hidden","true");
        artwork(thumbnail,title,true);
        const label=el("span","","feature-option-label");
        label.append(el("span",categoryLabels[category(title)]),el("strong",title.name));
        option.append(thumbnail,label);
        option.addEventListener("keydown",event=>{
            if(event.key!=="ArrowLeft"&&event.key!=="ArrowRight") return;
            event.preventDefault();
            const next=(index+(event.key==="ArrowRight"?1:-1)+picks.length)%picks.length;
            options.children[next].focus();
            showFeature(picks[next]);
        });
        return option;
    }));
    $("hero").hidden=state.view!=="catalog";
    $("hero").removeAttribute("aria-busy");
    if(!$("hero").classList.contains("has-ambient-motion")) setupHeroMotion($("hero"));
    showFeature(picks[0]);
}
async function boot() {
    $("empty").hidden=true;
    skeleton($("view-loading"),true,"catalog-loading-template");
    try {
        readCatalogLocation();
        await loadSession();
        const catalogLoaded=refreshCatalog();
        await Promise.all([catalogLoaded,loadFeatured(catalogLoaded)]);
        const titleId=new URLSearchParams(location.search).get("title");
        if(titleId&&/^-?\d+$/.test(titleId)) {
            try {
                const detail=await api("titles/"+titleId);
                if(!state.active) await showDetails(detail.title,detail);
            } catch(error) { notify(error.message); }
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
