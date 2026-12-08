"use strict";
const $ = id => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const state = {user:null, csrf:"", titles:[], view:"home", filter:"all", active:null, detail:null, accountMode:"login"};
const cards = new Map();
let detailRequest;
let toastTimer;
let searchTimer;
let pendingSave;
const watchUpdates=new Set();
let viewRequest=0;
let adminRequest=0;
let adminPage=1, adminQuery="", adminController;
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
function notify(message,undo) {
    const toast=$("toast"),action=$("toast-action");
    const dialogs=document.querySelectorAll("dialog[open]");
    (dialogs[dialogs.length-1]||document.body).append(toast);
    $("toast-message").textContent=message;
    action.hidden=!undo;
    action.onclick=undo?()=>busy(action,undo):null;
    toast.inert=false;
    toast.classList.add("visible");
    clearTimeout(toastTimer);
    toastTimer=setTimeout(()=>{
        if(toast.contains(document.activeElement)) action.blur();
        toast.inert=true;
        toast.classList.remove("visible");
    },undo?8000:3500);
}
async function api(path,method="GET",body,signal) {
    const response=await fetch("/api/"+path,{method,signal,credentials:path==="home"?"omit":"same-origin",headers:{"Content-Type":"application/json","X-CSRF-Token":state.csrf},body:body===undefined?undefined:JSON.stringify(body)});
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
    if(dialog.id==="details") dialog.returnScroll=window.scrollY;
    dialog.showModal();
    dialog.scrollTop=0;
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
    if(dialog.id==="details") window.scrollTo({top:dialog.returnScroll,behavior:"instant"});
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
    const source=title.artwork;
    if(!source) {onReady?.();return;}
    const alternate=source.url
        .replace(/^(https:\/\/images\.metahub\.space\/poster\/)medium\//,"$1small/")
        .replace(/^(https:\/\/image\.tmdb\.org\/t\/p\/)w500\//,"$1w342/");
    const alternatives=[...new Set([alternate,source.fallback_url])].filter(url=>url&&url!==source.url);
    const image=new Image();
    image.alt=title.name+" promotional artwork";
    image.loading=eager?"eager":"lazy";
    image.fetchPriority=eager?"high":"auto";
    image.decoding="async";
    image.referrerPolicy="no-referrer";
    const ready=()=>{
        if(image.parentElement!==frame) return;
        const usable=image.naturalWidth>=60&&image.naturalHeight>=60;
        if(!usable&&alternatives.length) {
            image.src=alternatives.shift();
            return;
        }
        image.onload=null;
        image.onerror=null;
        if(usable) {
            frame.classList.add("art-ready");
            image.dataset.dimensions=image.naturalWidth+"×"+image.naturalHeight;
        } else image.remove();
        onReady?.(frame.classList.contains("art-ready")?image.currentSrc:null);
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
const facetLabels={year_from:"From",year_to:"Through",runtime_min:"Min runtime",runtime_max:"Max runtime",box_office:"Has box office"};
let facets={};
const catalogParameters=["category","genre","q","sort","page","person","mode",...Object.keys(facetLabels)];
function readCatalogLocation() {
    const params=new URLSearchParams(location.search);
    const category=params.get("category");
    state.filter=["movies","series","anime"].includes(category)?category:"all";
    const genre=params.get("genre")?.slice(0,150);
    const legacyGenres={"sci-fi":"Science Fiction","science-fiction":"Science Fiction",sports:"Sport"};
    genreFilter=genre?(legacyGenres[genre.toLowerCase()]||genre):null;
    facets=Object.fromEntries(Object.keys(facetLabels).flatMap(key=>{
        const value=params.get(key);
        return value&&/^\d{1,4}$/.test(value)?[[key,value]]:[];
    }));
    $("search").value=(params.get("q")||"").slice(0,150);
    const sort=params.get("sort");
    $("sort").value=["new","rating"].includes(sort)?sort:"name";
    catalogPage=Math.max(1,Math.min(10000,Math.trunc(Number(params.get("page")))||1));
    const person=params.get("person");
    personFilter=person&&/^-?\d+$/.test(person)?person:null;
    showAllTitles=params.get("mode")==="all";
    updateCategoryControls();
}
function locationView() {
    const view=new URLSearchParams(location.search).get("view");
    if(view==="discover"||view==="catalog") return "catalog";
    return ["recommendations","box-office","watchlist","reviews","admin"].includes(view)?view:"home";
}
function updateViewLocation(view) {
    const url=new URL(location.href);
    if(view==="home") { url.search=""; url.hash=""; }
    else url.searchParams.set("view",view==="catalog"?"discover":view);
    if(url.href!==location.href) history.pushState(history.state,"",url.href);
}
function updateCatalogLocation(method) {
    if(state.view!=="catalog") return;
    const url=new URL(location.href);
    for(const key of catalogParameters) url.searchParams.delete(key);
    url.searchParams.set("view","discover");
    const filters={
        category:state.filter==="all"?"":state.filter,
        genre:genreFilter,q:$("search").value.trim(),
        sort:$("sort").value==="name"?"":$("sort").value,
        person:personFilter,mode:showAllTitles?"all":"",
        page:catalogPage>1?catalogPage:null,...facets
    };
    for(const [key,value] of Object.entries(filters)) if(value) url.searchParams.set(key,value);
    if(url.href!==location.href) history[method](history.state,"",url.href);
}
window.addEventListener("popstate",()=>{
    clearTimeout(searchTimer);
    readCatalogLocation();
    const view=locationView();
    if(view!==state.view) {
        if(view==="catalog") browsingContexts.set("catalog",{filter:state.filter,catalogPage,personFilter,genreFilter,
            watchStatus,facets,query:$("search").value,sort:$("sort").value,scroll:window.scrollY});
        setView(view,{recordHistory:false});
    } else if(view==="catalog") requestCatalog();
});
function updateCategoryControls() {
    for(const control of document.querySelectorAll("[data-filter]")) {
        control.setAttribute("aria-pressed",String(control.dataset.filter===state.filter));
    }
}
function resetFilters() {
    hideSuggestions();
    state.filter="all";
    personFilter=null;
    genreFilter=null;
    facets={};
    watchStatus=null;
    catalogPage=1;
    $("search").value="";
    $("sort").value="name";
    updateCategoryControls();
    $("search").focus({preventScroll:true});
    requestCatalog("pushState");
}
function renderFacets() {
    const form=$("advanced-filters");
    form.elements.genre.value=genreFilter||"";
    for(const key of Object.keys(facetLabels)) {
        if(key==="box_office") form.elements[key].checked=facets[key]==="1";
        else form.elements[key].value=facets[key]||"";
    }
    const chips=$("filter-chips");
    chips.replaceChildren(...Object.entries(facets).map(([key,value])=>{
        const label=facetLabels[key]+(key==="box_office"?"":" "+value);
        const chip=button(label+" ×",()=>{
            delete facets[key];
            catalogPage=1;
            $("filter-toggle").focus({preventScroll:true});
            requestCatalog("pushState");
        },"filter-chip");
        chip.setAttribute("aria-label","Remove filter "+label);
        return chip;
    }));
    chips.hidden=!chips.children.length;
}
function genreOptions(category) {
    return api("genres?"+new URLSearchParams({category}));
}
function updateGenreOptions(select,category) {
    return genreOptions(category).then(genres=>{
        if(select===$("catalog-genre")&&category!==state.filter) return;
        const selected=select===$("catalog-genre")?genreFilter:select.value;
        const names=genres.map(row=>row.genre_name);
        const any=el("option","Any genre");
        any.value="";
        select.replaceChildren(any,...genres.map(row=>{
            const option=el("option",row.genre_name);
            option.value=row.genre_name;
            return option;
        }));
        if(select===$("catalog-genre")&&selected&&!names.includes(selected)) genreFilter=null;
        select.value=select===$("catalog-genre")?genreFilter||"":names.includes(selected)?selected:"";
    });
}
function loadGenreOptions() {
    return Promise.all([
        updateGenreOptions($("catalog-genre"),state.filter),
        updateGenreOptions($("box-genre"),"movies"),
    ]);
}
$("filter-toggle").onclick=()=>{
    const form=$("advanced-filters");
    form.hidden=!form.hidden;
    $("filter-toggle").setAttribute("aria-expanded",String(!form.hidden));
    if(!form.hidden) {
        scrollToCatalog({focus:false});
        loadGenreOptions().catch(error=>notify(error.message));
    }
};
$("advanced-filters").onsubmit=event=>{
    event.preventDefault();
    const values=Object.fromEntries(new FormData(event.currentTarget));
    for(const [minimum,maximum] of [["year_from","year_to"],["runtime_min","runtime_max"]]) {
        if(values[minimum]&&values[maximum]&&Number(values[minimum])>Number(values[maximum])) {
            notify("The minimum must be at or below the maximum.");
            return;
        }
    }
    genreFilter=values.genre||null;
    facets=Object.fromEntries(Object.keys(facetLabels).filter(key=>values[key]).map(key=>[key,values[key]]));
    catalogPage=1;
    requestCatalog("pushState");
};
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
    for(const [key,value] of Object.entries(facets)) params.set(key,value);
    if(watchStatus&&state.view==="watchlist") params.set("status",watchStatus);
    const browseMode=state.view==="catalog"&&!personFilter&&!genreFilter&&!Object.keys(facets).length&&!$("search").value.trim()&&$("sort").value==="name";
    renderFacets();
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
        renderSuggestions(result.items,params.get("q"));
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
    link.addEventListener("click",async event=>{
        if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey) return;
        event.preventDefault();
        await setView("catalog");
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
    score.textContent=title.watch_status||(title.external_score!=null?"External · "+Number(title.external_score).toFixed(1):title.avg_rating?"★ "+Number(title.avg_rating).toFixed(1):"");
    score.hidden=!score.textContent;
    const save=card.querySelector(".save-button");
    const icon=title.watch_status?"✓":"+";
    if(save.textContent!==icon) {
        save.textContent=icon;
        if(card.isConnected) animate(save,[{scale:.82},{scale:1}],{duration:185});
    }
    save.setAttribute("aria-label",(title.watch_status?"Remove ":"Add ")+title.name+(title.watch_status?" from":" to")+" watchlist");
    save.setAttribute("aria-pressed",String(Boolean(title.watch_status)));
    const quick=card.querySelector(".watch-quick");
    quick.hidden=state.view!=="watchlist"||!title.watch_status;
    quick.querySelector("select").value=title.watch_status||"Plan to Watch";
    quick.querySelector("button").hidden=title.format!=="Series"||title.watch_status!=="Watching";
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
    const quick=el("div","","watch-quick");
    const status=el("select");
    status.setAttribute("aria-label","Watch status for "+title.name);
    for(const value of ["Plan to Watch","Watching","Completed","Dropped"]) status.add(new Option(value,value));
    status.onchange=()=>busy(status,async()=>{
        try {
            await api("watchlist/"+card.titleData.title_id,"PUT",{status:status.value});
            await refreshCatalog();
            notify("Watch status updated.");
        } catch(error) {status.value=card.titleData.watch_status;throw error;}
    });
    const next=button("Mark next watched",()=>busy(next,()=>markNext(card.titleData)),"outline");
    quick.append(status,next);
    card.append(poster,copy,save,quick);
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
                const more=button("See all",()=>{
                    genreFilter=genre;
                    state.filter=key;
                    updateCategoryControls();
                    catalogPage=1;
                    requestCatalog("pushState",scrollToCatalog({wait:true}));
                },"text-button shelf-more");
                more.setAttribute("aria-label","See all "+genre+" "+label.toLowerCase());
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
            :button("Clear filters",resetFilters));
    }
}
async function toggleWatch(title) {
    if(!state.user) {
        pendingSave=title;
        showAccount("login","Sign in to save "+title.name+" to your watchlist.");
        return;
    }
    const previous={status:title.watch_status,last_episode_id:title.last_episode_id};
    const next={status:previous.status?null:"Plan to Watch",last_episode_id:null};
    await writeWatch(title,next,previous);
}
async function writeWatch(title,next,previous,allowUndo=true) {
    const id=title.title_id;
    if(watchUpdates.has(id)) return;
    watchUpdates.add(id);
    function preview(entry) {
        const fields={watch_status:entry.status,last_episode_id:entry.last_episode_id};
        for(const item of state.titles) if(item.title_id===id) Object.assign(item,fields);
        const card=cards.get(id);
        if(card) updateCard(card,{...card.titleData,...fields});
        if(state.active?.title_id===id) {
            Object.assign(state.active,fields);
            $("detail-save").textContent=entry.status?"Manage progress":"＋ Add to watchlist";
        }
    }
    preview(next);
    try {
        await api("watchlist/"+id,next.status?"PUT":"DELETE",next.status?next:undefined);
    } catch(error) {
        preview(previous);
        throw error;
    } finally {
        watchUpdates.delete(id);
    }
    notify(next.status?"Added to watchlist.":"Removed from watchlist.",
        allowUndo?()=>writeWatch(title,previous,next,false):null);
    try {
        await refreshCatalog();
        if(state.active?.title_id===id) renderDetail();
    } catch(error) {
        console.warn("Watchlist saved, but the catalog refresh failed.",error);
    }
}
async function setView(view,{recordHistory=true}={}) {
    if(!["home","catalog","box-office"].includes(view)&&!requireAccount(view==="recommendations"?"Sign in to see your recommendations.":view==="reviews"?"Sign in to see your reviews.":"Sign in to see your watchlist.")) return;
    if(recordHistory) updateViewLocation(view);
    if(view==="home") browsingContexts.delete("home");
    if(view===state.view) {
        if(view==="home") {
            state.filter="all"; catalogPage=1; personFilter=undefined; genreFilter=""; facets={}; watchStatus=undefined;
            $("search").value=""; $("sort").value="name"; updateCategoryControls();
        }
        return;
    }
    hideSuggestions();
    const request=++viewRequest;
    browsingContexts.set(state.view,{filter:state.filter,catalogPage,personFilter,genreFilter,watchStatus,facets,
        query:$("search").value,sort:$("sort").value,scroll:window.scrollY});
    state.view=view;
    catalogRequest?.abort();
    clearTimeout(searchTimer);
    const context=browsingContexts.get(view);
    catalogPage=context?.catalogPage||1;
    personFilter=context?.personFilter;
    genreFilter=context?.genreFilter;
    facets=context?.facets||{};
    watchStatus=context?.watchStatus;
    state.filter=context?.filter||"all";
    $("search").value=context?.query||"";
    $("sort").value=context?.sort||"name";
    for(const option of document.querySelectorAll("[data-watch-sort]")) option.hidden=view!=="watchlist";
    updateCategoryControls();
    for(const control of document.querySelectorAll("[data-view]")) control.setAttribute("aria-pressed",String(control.dataset.view===view));
    $("hero").hidden=view!=="home"||!$("featured-title").textContent;
    $("home-curation").hidden=view!=="home";
    $("library").hidden=view==="home";
    if(view==="home") {
        hideSuggestions();
        skeleton($("view-loading"),false);
        window.scrollTo({top:0,behavior:"instant"});
        loadHome().catch(()=>{});
        if(state.user) loadContinueWatching().catch(()=>{});
        return;
    }
    $("library-heading").textContent={catalog:"Browse catalog",recommendations:"Recommendations",watchlist:"Your watchlist",reviews:"Your reviews",admin:"Catalog workspace","box-office":"Box office"}[view];
    $("library-eyebrow").hidden=view!=="catalog";
    $("discover-description").hidden=view!=="catalog";
    $("catalog-tools").hidden=!["catalog","watchlist"].includes(view);
    $("advanced-filters").hidden=true;
    $("filter-toggle").setAttribute("aria-expanded","false");
    $("catalog-tools").dataset.catalogView=view;
    $("gallery").hidden=$("catalog-tools").hidden;
    $("catalog-pages").hidden=true;
    $("watch-summary").hidden=true;
    $("continue-watching").hidden=true;
    $("filter-chips").hidden=true;
    $("box-office-view").hidden=view!=="box-office";
    $("recommendations-view").hidden=view!=="recommendations";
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
        else if(view==="recommendations") await loadRecommendations();
        else if(view==="box-office") {
            loadGenreOptions().catch(error=>notify(error.message));
            await loadBoxOffice();
        }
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
$("browse-catalog").onclick=async()=>{
    await setView("catalog");
    scrollToCatalog({focus:false});
};
$("home-explore").onclick=async()=>{
    await setView("catalog");
    scrollToCatalog({focus:false});
};

async function loadContinueWatching(signal) {
    const rows=await api("continue-watching","GET",undefined,signal);
    if(signal?.aborted||state.view!=="home"||!state.user) return;
    const previousFocus=document.activeElement?.dataset.progressTitle;
    $("continue-items").replaceChildren(...rows.map(row=>{
        const card=el("article","","continue-card");
        const title=button(row.name,()=>busy(title,async()=>{
            const detail=await api("titles/"+row.title_id);
            await showDetails(detail.title,detail);
            selectTab("progress");
            $("tab-progress").focus({preventScroll:true});
        }),"text-button continue-title");
        const poster=el("span","","poster");
        poster.setAttribute("aria-hidden","true");
        artwork(poster,row);
        const copy=el("span","","continue-copy");
        copy.append(title);
        if(row.last_name) copy.append(el("span","Last watched: "+row.last_name));
        if(row.next_name) copy.append(el("span","Next in catalog: S"+row.season_no+" E"+row.episode_no+" · "+row.next_name));
        else if(row.format==="Series") copy.append(el("span","No later episode in the catalog"));
        else copy.append(el("span","Watching"));
        if(row.episodes_in_catalog>0) {
            const label=row.episodes_watched+" of "+row.episodes_in_catalog+" catalog episodes watched";
            const progress=el("progress");
            progress.max=row.episodes_in_catalog;
            progress.value=row.episodes_watched;
            progress.setAttribute("aria-label",label);
            copy.append(progress,el("small",label));
        }
        if(row.next_episode_id!=null) {
            const watched=button("Mark watched",()=>busy(watched,async()=>{
                try {
                    await api("watchlist/"+row.title_id,"PUT",{status:"Watching",
                        last_episode_id:row.next_episode_id,previous_episode_id:row.last_episode_id});
                } catch(error) {
                    await loadContinueWatching();
                    throw error;
                }
                await loadContinueWatching();
                notify("Marked S"+row.season_no+" E"+row.episode_no+" watched.");
            }),"outline");
            watched.dataset.progressTitle=String(row.title_id);
            copy.append(watched);
        }
        if(previousFocus===String(row.title_id)) requestAnimationFrame(()=>
            (copy.querySelector("[data-progress-title]")||title).focus({preventScroll:true}));
        card.append(poster,copy);
        return card;
    }));
    $("continue-watching").hidden=!rows.length;
}

const usd=new Intl.NumberFormat(undefined,{style:"currency",currency:"USD",maximumFractionDigits:0});
let recommendationRequest;
let similarTitle;
function recommendationSkeleton() {
    const results=$("recommendation-results");
    results.replaceChildren(...Array.from({length:3},()=> {
        const row=el("section","","recommendation-skeleton");
        const heading=el("i");
        const strip=el("div","","recommendation-skeleton-strip");
        for(let index=0;index<5;index++) strip.append(el("i"));
        row.append(heading,strip);
        return row;
    }));
}
async function loadRecommendations() {
    recommendationRequest?.abort();
    const controller=new AbortController();
    recommendationRequest=controller;
    const results=$("recommendation-results");
    results.setAttribute("aria-busy","true");
    $("result-count").textContent="Finding picks…";
    recommendationSkeleton();
    $("clear-similar").hidden=!similarTitle;
    try {
        const path="recommendations"+(similarTitle?"?similar="+encodeURIComponent(similarTitle.title_id):"");
        const response=await api(path,"GET",undefined,controller.signal);
        if(controller.signal.aborted||state.view!=="recommendations") return;
        results.replaceChildren(...response.rows.map(row=>{
            const section=el("section","","recommendation-row");
            const header=el("div","","recommendation-row-header");
            header.append(el("h3",row.title));
            const controls=el("div","","recommendation-row-controls");
            const track=el("div","","recommendation-track");
            track.setAttribute("aria-label",row.title);
            track.tabIndex=0;
            controls.append(
                button("‹",()=>track.scrollBy({left:-track.clientWidth*.8,behavior:reduced.matches?"auto":"smooth"}),"outline"),
                button("›",()=>track.scrollBy({left:track.clientWidth*.8,behavior:reduced.matches?"auto":"smooth"}),"outline"),
            );
            controls.children[0].setAttribute("aria-label","Scroll "+row.title+" left");
            controls.children[1].setAttribute("aria-label","Scroll "+row.title+" right");
            for(const title of row.items) {
                const card=makeHomeCard(title);
                if(state.user) {
                    const dismiss=button("Not interested",()=>busy(dismiss,async()=>{
                        const dismissPath="recommendations/"+title.title_id+"/dismiss";
                        await api(dismissPath,"PUT");
                        await loadRecommendations();
                        notify("Pick dismissed.",async()=>{
                            await api(dismissPath,"DELETE");
                            await loadRecommendations();
                        });
                    }),"text-button");
                    card.querySelector(".home-card-copy").append(dismiss);
                }
                track.append(card);
            }
            header.append(controls);
            section.append(header,track);
            return section;
        }));
        $("result-count").textContent=response.items.length?response.items.length+" picks":"No picks";
        if(!response.rows.length) {
            const empty=el("p","Add a title to your watchlist, review something you’ve seen, or open a few title pages to build your recommendations.","muted");
            if(similarTitle) empty.textContent="No similar titles are available for this selection yet.";
            empty.className="recommendation-empty";
            empty.setAttribute("role","status");
            results.replaceChildren(empty);
        }
        animate(results,fadeIn,{duration:190});
    } catch(error) {
        if(error.name!=="AbortError"&&!controller.signal.aborted&&state.view==="recommendations") {
            $("result-count").textContent="Unavailable";
            const message=el("p","Couldn’t load recommendations right now.","muted");
            message.setAttribute("role","alert");
            const retry=button("Try again",loadRecommendations,"outline");
            results.replaceChildren(message,retry);
        }
    } finally {
        if(recommendationRequest===controller) results.removeAttribute("aria-busy");
    }
}
$("clear-similar").onclick=()=>{
    similarTitle=null;
    loadRecommendations();
};
let boxRequest;
let boxPage=1;
function updateBoxOptions(name,values,allLabel,preferred) {
    const select=$("box-office-filters").elements.namedItem(name);
    const current=select.value;
    select.replaceChildren(...(allLabel?[new Option(allLabel,"")]:[]),...values.map(value=>new Option(value,value)));
    select.value=values.includes(current)?current:(values.includes(preferred)?preferred:(values[0]||""));
}
async function loadBoxOffice() {
    boxRequest?.abort();
    const controller=new AbortController();
    boxRequest=controller;
    const chart=$("box-office-rankings");
    chart.setAttribute("aria-busy","true");
    const params=new URLSearchParams(new FormData($("box-office-filters")));
    params.set("page",String(boxPage));
    try {
        const response=await api("box-office?"+params,"GET",undefined,controller.signal);
        if(controller.signal.aborted||state.view!=="box-office") return;
        updateBoxOptions("market",response.markets,"All markets","Worldwide");
        updateBoxOptions("currency",response.currencies,null,"USD");
        updateBoxOptions("source",response.sources,"All sources","");
        $("result-count").textContent=response.records.toLocaleString()+" reports";
        $("box-office-summary").replaceChildren(
            el("strong",response.movies.toLocaleString()),el("span","movies with matching reports"),
            el("strong",response.records.toLocaleString()),el("span","latest source reports")
        );
        const amounts=response.items.map(row=>Number(row.gross_amount)||0);
        const max=Math.max(...amounts,1);
        chart.replaceChildren(...response.items.map(row=>{
            const card=el("article","","box-office-card");
            const poster=el("div","","poster box-office-poster");
            artwork(poster,row);
            const body=el("div","","box-office-card-body");
            const meta=el("div","","box-office-meta");
            meta.append(el("span","#"+row.gross_rank,"box-office-rank"),el("span",row.source,"box-office-source"));
            const title=button(row.name,()=>busy(title,async()=>{
                const detail=await api("titles/"+row.title_id);
                await showDetails(detail.title,detail);
            }),"text-button box-office-title");
            const facts=el("div","","box-office-facts");
            facts.append(el("span",[row.release_year,row.region].filter(Boolean).join(" · ")),
                el("strong",Number(row.gross_amount).toLocaleString(undefined,{style:"currency",currency:row.currency,currencyDisplay:"code",maximumFractionDigits:0})));
            const bar=el("div","","box-office-bar");
            const fill=el("span");fill.style.width=(100*Number(row.gross_amount)/max)+"%";bar.append(fill);
            const date=row.as_of_date||row.retrieved_on;
            const note=row.as_of_date?"Reported through ":"Retrieved ";
            body.append(meta,title,facts,bar,el("small",note+new Date(date).toLocaleDateString(undefined,{dateStyle:"medium",timeZone:"UTC"}),"muted"));
            card.append(poster,body);return card;
        }));
        if(!response.items.length) chart.append(el("p","No reported grosses match these filters.","empty"));
        const pages=response.pages||1;
        $("box-office-pages").hidden=pages<=1;
        $("box-office-page-label").textContent="Page "+response.page+" of "+pages;
        $("box-office-prev").disabled=response.page<=1;
        $("box-office-next").disabled=response.page>=pages;
        $("box-office-caption").textContent="Latest available report for each source and market; ranks compare the selected currency.";
    } catch(error) {
        if(error.name!=="AbortError") throw error;
    } finally {
        if(boxRequest===controller) chart.removeAttribute("aria-busy");
    }
}
$("box-office-filters").onsubmit=event=>{
    event.preventDefault();boxPage=1;loadBoxOffice().catch(error=>notify(error.message));
};
$("box-office-prev").onclick=()=>{if(boxPage>1){boxPage--;loadBoxOffice().catch(error=>notify(error.message));}};
$("box-office-next").onclick=()=>{boxPage++;loadBoxOffice().catch(error=>notify(error.message));};

for(const control of document.querySelectorAll("[data-filter]")) control.onclick=()=>{
    genreFilter=null;
    state.filter=control.dataset.filter;
    updateCategoryControls();
    if(!$("advanced-filters").hidden) loadGenreOptions().catch(error=>notify(error.message));
    catalogPage=1;
    requestCatalog("pushState");
};
$("search").oninput=()=>{
    personFilter=null;
    catalogPage=1;
    hideSuggestions();
    clearTimeout(searchTimer);
    searchTimer=setTimeout(()=>requestCatalog("replaceState"),200);
};
const search=$("search"),suggestions=$("search-suggestions");
function hideSuggestions() {
    $("search-suggestions").hidden=true;
}
function renderSuggestions(items,query) {
    const field=search.closest(".search-field");
    const term=(query||"").trim().toLowerCase();
    if(state.view!=="catalog"||term.length<2||search.value.trim().toLowerCase()!==term
        ||!field.contains(document.activeElement)) return;
    const matches=items.slice(0,5);
    suggestions.replaceChildren(...matches.map(title=>{
        const result=button("",()=>{
            search.focus({preventScroll:true});
            hideSuggestions();
            showDetails(title);
        },"search-suggestion");
        const poster=el("span","","poster");
        poster.setAttribute("aria-hidden","true");
        artwork(poster,title,true);
        const label=el("span","","suggestion-label");
        label.append(el("strong",title.name),el("small",[title.release_year,type(title)].filter(Boolean).join(" · ")));
        result.append(poster,label);
        return result;
    }));
    suggestions.hidden=!matches.length;
    if(matches.length) animate(suggestions,enter,{duration:165});
}
search.closest(".search-field").addEventListener("focusout",event=>{
    if(!event.currentTarget.contains(event.relatedTarget)) hideSuggestions();
});
search.closest(".search-field").addEventListener("keydown",event=>{
    if(suggestions.hidden) return;
    const options=[search,...suggestions.children];
    const current=options.indexOf(document.activeElement);
    if(event.key==="ArrowDown"||event.key==="ArrowUp") {
        event.preventDefault();
        options[(current+(event.key==="ArrowDown"?1:-1)+options.length)%options.length].focus();
    } else if(event.key==="Escape"||(event.key==="Enter"&&current===0)) {
        event.preventDefault();
        search.focus();
        hideSuggestions();
    }
});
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

const accountModes={
    login:["Welcome back.","Sign in"],
    register:["Create an account","Create account"],
    profile:["Your account","Save profile"]
};
function showAccount(mode,reason="") {
    state.accountMode=mode;
    const profile=mode==="profile",register=mode==="register";
    const dialog=$("account");
    const [heading,submitText]=accountModes[mode];
    $("account-heading").textContent=heading;
    $("account-context").textContent=reason;
    $("account-context").hidden=!reason;
    $("username-label").hidden=!profile&&!register;
    $("country-label").hidden=!profile;
    $("email-label").hidden=profile;
    $("password-label").hidden=profile;
    $("password-field-label").textContent=register?"Password (at least 12 characters)":"Password";
    const form=$("account-form");
    const email=dialog.open?form.elements.email.value:"";
    form.reset();
    form.elements.email.value=email;
    form.elements.username.required=profile||register;
    form.elements.email.required=!profile;
    form.elements.password.required=!profile;
    form.elements.username.disabled=!profile&&!register;
    form.elements.country.disabled=!profile;
    form.elements.email.disabled=profile;
    form.elements.password.disabled=profile;
    form.elements.password.minLength=register?12:1;
    form.elements.password.autocomplete=register?"new-password":"current-password";
    if(profile) {
        form.elements.username.value=state.user.username;
        form.elements.country.value=state.user.country||"";
    }
    form.querySelector(".form-error").textContent="";
    $("account-submit").textContent=submitText;
    $("account-switch").hidden=profile;
    $("account-switch").textContent=mode==="login"?"Create an account":"Back to sign in";
    $("logout").hidden=!profile;
    if(!dialog.open) openDialog(dialog);
    (profile||register?form.elements.username:form.elements.email).focus({preventScroll:true});
}
$("account-button").onclick=()=>showAccount(state.user?"profile":"login");
$("account").addEventListener("close",()=>{pendingSave=null;});
$("account-switch").onclick=()=>showAccount(state.accountMode==="login"?"register":"login");
$("account-form").onsubmit=async event=>{
    event.preventDefault();
    const form=event.currentTarget,submit=$("account-submit");
    setPending(submit,true);
    try {
        const mode=state.accountMode;
        const formValues=Object.fromEntries(new FormData(form));
        await api(mode,mode==="profile"?"PATCH":"POST",formValues);
        await loadSession();
        const save=pendingSave;
        pendingSave=null;
        await closeDialog($("account"));
        if(save) {
            const {title}=await api("titles/"+save.title_id);
            if(!title.watch_status) {
                await writeWatch(title,{status:"Plan to Watch",last_episode_id:null},
                    {status:null,last_episode_id:null});
                return;
            }
        }
        await refreshCatalog();
        if(state.view==="recommendations") await loadRecommendations();
        if(state.view==="home") await loadContinueWatching();
        if(state.active) renderDetail();
        notify(state.accountMode==="profile"?"Profile updated.":"Welcome, "+state.user.username+".");
    } catch(error) {
        if($("account").open) form.querySelector(".form-error").textContent=error.message;
        else notify(error.message);
    }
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
    $("detail-rating").textContent=title.avg_rating?"ScreenShelf · "+rating(title):"No ScreenShelf ratings yet";
    $("detail-external-ratings").hidden=true;
    $("detail-synopsis").textContent=title.synopsis||"";
    artwork($("detail-poster"),title,true);
    const source=title.artwork;
    $("poster-source").hidden=!source;
    if(source) $("poster-source").href=source.source||source.url;
    skeleton($("detail-overview"),true);
    $("detail-related").hidden=true;
    $("related-grid").replaceChildren();
    skeleton($("panel-progress"),true);
    skeleton($("panel-reviews"),true);
    $("detail-save").disabled=true;
    $("detail-next").hidden=true;
    $("detail-compare").hidden=title.format!=="Movie";
    $("detail-compare").disabled=true;
    updateCompareControls();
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
        $("detail-compare").disabled=false;
        showRelated(details.title,signal).catch(()=>{});
    } catch(error) {
        if(signal.aborted) return;
        for(const id of ["detail-overview","panel-progress","panel-reviews"]) $(id).textContent=error.message;
    }
}
const comparisonTitles=new Map();
function updateCompareControls() {
    const count=comparisonTitles.size;
    $("open-compare").hidden=!count;
    $("open-compare").textContent="Compare films ("+count+"/2)";
    $("detail-compare").textContent=comparisonTitles.has(state.active?.title_id)?"Remove from comparison":"Add to comparison";
}
function compareGrosses(movies) {
    const markets=movies.map(movie=>{
        const rows=new Map();
        for(const row of movie.box_office) {
            const match=row.source.match(/^https:\/\/www\.boxofficemojo\.com\/(title|releasegroup)\//);
            if(!match||row.currency!=="USD") continue;
            const key=JSON.stringify([match[1],row.region,row.as_of_date,row.retrieved_on]);
            if(!rows.has(key)||row.box_office_id>rows.get(key).box_office_id) rows.set(key,row);
        }
        return rows;
    });
    return [...markets[0]].flatMap(([key,left])=>{
        const right=markets[1].get(key);
        if(!right) return [];
        const type=JSON.parse(key)[0]==="title"?"Lifetime":"Release group";
        return [[type+" · "+left.region,left,right]];
    });
}
async function openComparison() {
    const dialog=$("comparison");
    const content=$("compare-content");
    const ids=[...comparisonTitles.keys()];
    if(dialog.open||!ids.length) return;
    if(ids.length===1) {
        const [id]=ids;
        const remove=button("Remove "+comparisonTitles.get(id),()=>{
            comparisonTitles.delete(id);
            closeDialog(dialog);
            updateCompareControls();
        },"outline");
        content.replaceChildren(el("p","Open another film and add it to the comparison."),remove);
        openDialog(dialog);
        return;
    }
    skeleton(content,true);
    openDialog(dialog);
    try {
        const movies=await Promise.all(ids.map(id=>api("titles/"+id)));
        if(!dialog.open) return;
        const table=el("table","","compare-table");
        const head=el("tr");
        head.append(el("th","Details"));
        for(const {title} of movies) {
            const heading=el("th");
            const poster=el("span","","poster compare-poster");
            artwork(poster,title);
            const remove=button("Remove",()=>{
                comparisonTitles.delete(title.title_id);
                updateCompareControls();
                closeDialog(dialog);
            },"text-button");
            remove.setAttribute("aria-label","Remove "+title.name+" from comparison");
            heading.append(poster,el("strong",title.name),remove);
            head.append(heading);
        }
        const thead=el("thead");thead.append(head);
        const body=el("tbody");
        const addRow=(label,values)=>{
            const row=el("tr");
            const name=el("th",label);name.scope="row";row.append(name);
            for(const value of values) {
                const cell=el("td");
                cell.append(value);
                row.append(cell);
            }
            body.append(row);
        };
        const titles=movies.map(movie=>movie.title);
        addRow("Release year",titles.map(title=>String(title.release_year||"—")));
        addRow("Runtime",titles.map(title=>title.runtime_min?title.runtime_min+" min":"—"));
        addRow("Genres",titles.map(title=>title.genres.join(", ")||"—"));
        addRow("Rating",titles.map(rating));
        const grosses=compareGrosses(movies);
        for(const [label,left,right] of grosses) {
            addRow(label,[left,right].map(row=>{
                const source=el("a",usd.format(Number(row.gross_amount))+" ↗");
                source.href=row.source;source.target="_blank";source.rel="noopener noreferrer";
                return source;
            }));
        }
        table.append(thead,body);
        const wrap=el("div","","table-wrap");wrap.append(table);
        content.replaceChildren(wrap);
        if(!grosses.length) content.append(el("p","These films have no box-office figures with matching markets and reporting scope.","muted"));
    } catch(error) { if(dialog.open) content.textContent=error.message; }
}
$("open-compare").onclick=openComparison;
$("detail-compare").onclick=async()=>{
    const title=state.active;
    if(title?.format!=="Movie") return;
    if(comparisonTitles.has(title.title_id)) comparisonTitles.delete(title.title_id);
    else {
        if(comparisonTitles.size===2) {notify("Remove a film from the current comparison first.");return;}
        comparisonTitles.set(title.title_id,title.name);
    }
    updateCompareControls();
    if(comparisonTitles.size===2) {
        await closeDialog($("details"));
        $("open-compare").focus({preventScroll:true});
        openComparison();
    } else if(comparisonTitles.size) notify("Add one more film to compare.");
};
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
    $("detail-rating").textContent=t.avg_rating?"ScreenShelf · "+rating(t)+" · "+reviews:"No ScreenShelf ratings yet";
    const external=$("detail-external-ratings");
    external.replaceChildren(...(d.external_ratings||[]).map(row=>{
        const item=el("li");
        const source=el("a",row.provider);
        source.href=row.source_url;
        source.target="_blank";
        source.rel="noopener noreferrer";
        const votes=row.vote_count?" · "+Number(row.vote_count).toLocaleString()+" votes":"";
        item.append(source,document.createTextNode(" · "+Number(row.score).toFixed(1)+" / 10"+votes));
        return item;
    }));
    external.hidden=!external.children.length;
    $("detail-save").disabled=false;
    $("detail-save").textContent=t.watch_status?"Manage progress":"＋ Add to watchlist";
    const lastIndex=d.episodes.findIndex(episode=>episode.episode_id===t.last_episode_id);
    $("detail-next").hidden=t.watch_status!=="Watching"||!d.episodes[lastIndex+1];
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
                return [row.region,gross+" · "+dateLabel+" · "+row.source];
            })));
        }
    }
    if(d.episodes.length) {
        const episodeSection=el("section","","detail-section season-list");
        episodeSection.append(el("h3","Episodes in the catalog"));
        const seasons=new Map();
        for(const episode of d.episodes) {
            const number=Number(episode.season_no)||0;
            if(!seasons.has(number)) seasons.set(number,[]);
            seasons.get(number).push(episode);
        }
        for(const [season,episodes] of [...seasons].sort((a,b)=>a[0]-b[0])) {
            const disclosure=el("details","","season-disclosure");
            const label=season===0?"Specials":"Season "+season;
            disclosure.append(el("summary",label+" · "+episodes.length+" "+(episodes.length===1?"episode":"episodes")));
            const list=el("ol","","season-episodes");
            for(const episode of episodes) {
                const row=el("li");
                row.append(el("span","Episode "+episode.episode_no,"muted"),document.createTextNode(episode.name));
                list.append(row);
            }
            disclosure.append(list); episodeSection.append(disclosure);
        }
        overview.append(episodeSection);
    }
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
async function markNext(title) {
    await api("watchlist/"+title.title_id+"/next","POST",{previous_episode_id:title.last_episode_id??null});
    await refreshCatalog();
    if(state.view==="home") await loadContinueWatching();
    if(state.active?.title_id===title.title_id) renderDetail();
    notify("Next catalog episode marked watched.");
}
$("detail-next").onclick=()=>busy($("detail-next"),()=>markNext(state.active));
$("detail-similar").onclick=async()=>{
    if(!state.active) return;
    similarTitle=state.active;
    await closeDialog($("details"));
    if(state.view==="recommendations") await loadRecommendations();
    else await setView("recommendations");
};
let issueTitle;
$("detail-report").onclick=()=>{
    if(!requireAccount("Sign in to report a catalog issue.")) return;
    issueTitle=state.active;
    $("catalog-issue-form").reset();
    $("catalog-issue-form").querySelector(".form-error").textContent="";
    openDialog($("catalog-issue"));
};
$("catalog-issue-form").onsubmit=async event=>{
    event.preventDefault();
    const form=event.currentTarget,submit=form.querySelector("[type=submit]");
    setPending(submit,true);
    try {
        await api("titles/"+issueTitle.title_id+"/issues","POST",Object.fromEntries(new FormData(form)));
        await closeDialog($("catalog-issue"));
        notify("Catalog issue reported.");
    } catch(error) {form.querySelector(".form-error").textContent=error.message;}
    finally {setPending(submit,false);}
};
function renderProgress() {
    const panel=$("panel-progress");panel.replaceChildren();
    if(!state.user) {panel.append(button("Sign in to track progress",()=>showAccount("login","Sign in to track your viewing."),"gold"));return;}
    const title=state.active,form=el("form","","form-stack");
    field(form,"Watch status","status","text",title.watch_status||"Plan to Watch",["Plan to Watch","Watching","Completed","Dropped"].map(s=>[s,s]));
    const episodes=state.detail.episodes;
    if(title.format==="Series") form.append(el("p",episodes.length
        ?episodes.length+" episodes listed in ScreenShelf. Some seasons may be incomplete."
        :"No episodes are listed for this series yet.","muted"));
    if(episodes.length) {
        const last=episodes.find(episode=>episode.episode_id===title.last_episode_id);
        const seasons=[...new Set(episodes.map(episode=>episode.season_no))];
        const season=field(form,"Season","season","text",last?.season_no??seasons[0],seasons.map(n=>[n,"Season "+n]));
        const episode=field(form,"Last watched episode","last_episode_id","text","",[]);
        const updateEpisodes=()=>{
            const options=episodes.filter(item=>item.season_no===Number(season.value));
            episode.replaceChildren(new Option("No episode selected",""),...options.map(e=>new Option("E"+e.episode_no+" · "+e.name,e.episode_id)));
            if(last?.season_no===Number(season.value)) episode.value=last.episode_id;
        };
        season.onchange=updateEpisodes;
        updateEpisodes();
    }
    const {error,submit}=formFooter(form,"Save progress");
    form.onsubmit=async event=>{
        event.preventDefault();setPending(submit,true);
        const values=Object.fromEntries(new FormData(form));
        delete values.season;
        values.last_episode_id=values.last_episode_id?Number(values.last_episode_id):null;
        try {await api("watchlist/"+title.title_id,"PUT",values);await refreshCatalog();renderDetail();notify("Progress saved.");}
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
    const counts=new Map(state.detail.ratings.map(row=>[row.rating,Number(row.total)]));
    if(counts.size) {
        const histogram=el("section","","rating-chart");
        histogram.append(el("h3","Rating breakdown"));
        const maximum=Math.max(...counts.values());
        for(let score=10;score>=1;score--) {
            const total=counts.get(score)||0;
            const bar=el("meter");
            bar.max=maximum;
            bar.value=total;
            bar.setAttribute("aria-label",score+" out of 10, "+total+" ratings");
            const row=el("div","","rating-chart-row");
            row.append(el("span",score+" / 10"),bar,el("span",String(total)));
            histogram.append(row);
        }
        panel.append(histogram);
    }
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
function repairQuality(record) {
    const form=$("editor-form");
    form.replaceChildren();
    $("editor-heading").textContent="Repair "+record.name;
    field(form,"Replacement synopsis","synopsis","textarea");
    field(form,"Replacement poster URL","poster","url");
    field(form,"Poster source page","source","url");
    const {error,submit}=formFooter(form,record.issue_id?"Save and resolve report":"Save correction");
    form.onsubmit=async event=>{
        event.preventDefault();
        await busy(submit,async()=>{
            try {
                await api("admin/catalog-quality/repair/"+record.title_id,"POST",
                    {...Object.fromEntries(new FormData(form)),issue_id:record.issue_id});
                await closeDialog($("editor"));
                await loadAdmin();
            } catch(problem) {error.textContent=problem.message;}
        });
    };
    openDialog($("editor"));
}
async function loadAdmin() {
    const name=$("admin-resource").value,definition=resources[name];
    const request=++adminRequest;
    adminController?.abort();
    adminController=new AbortController();
    const signal=adminController.signal;
    const current=()=>request===adminRequest&&state.view==="admin";
    $("admin-head").replaceChildren();
    $("admin-rows").replaceChildren();
    $("admin-pages").hidden=true;
    const browseOnly=name==="audit"||name==="quality";
    $("quality-filter").hidden=name!=="quality";
    $("admin-search").hidden=browseOnly;
    $("admin-add").hidden=browseOnly||["users","reviews"].includes(name);
    $("result-count").textContent="Loading records…";
    $("admin-table").setAttribute("aria-busy","true");
    try {
        if(name==="quality") {
            $("admin-add").hidden=true;
            const records=await api("admin/catalog-quality?"+new URLSearchParams({check:$("quality-check").value}),"GET",undefined,signal);
            if(!current()) return;
            $("result-count").textContent=records.length+" results"+(records.length===100?" shown":"");
            const header=el("tr");
            for(const label of ["Title","Issue","Details","Action"]) header.append(el("th",label));
            $("admin-head").replaceChildren(header);
            $("admin-rows").replaceChildren(...records.map(record=>{
                const row=el("tr");
                const name=el("td");
                name.append(button(record.name,()=>busy(name.firstChild,async()=>{
                    const detail=await api("titles/"+record.title_id);
                    await showDetails(detail.title,detail);
                }),"text-button"));
                const actions=el("td");
                actions.append(button("Repair",()=>repairQuality(record),"outline"));
                if(record.issue_id) {
                    const resolve=button("Resolve",()=>busy(resolve,async()=>{
                        await api("admin/catalog-quality/"+record.issue_id,"PATCH");
                        await loadAdmin();
                        notify("Report resolved.");
                    }),"outline");
                    actions.append(resolve);
                }
                row.append(name,el("td",record.kind),el("td",record.description||""),actions);
                return row;
            }));
            return;
        }
        if(name==="audit") {
            const records=await api("admin/audit","GET",undefined,signal);
            if(!current()) return;
            $("result-count").textContent=records.length+" recent changes";
            const header=el("tr");
            for(const label of ["Time","Administrator","Record","Operation","Changed fields"]) header.append(el("th",label));
            $("admin-head").replaceChildren(header);
            $("admin-rows").replaceChildren(...records.map(record=>{
                const row=el("tr");
                const key=Object.entries(record.record_key).map(([label,value])=>labelFor(label)+" "+value).join(", ");
                for(const value of [new Date(record.occurred_at).toLocaleString(),record.username||("Account #"+record.actor_id),
                    labelFor(record.resource)+" · "+key,record.action,record.changed_fields.map(labelFor).join(", ")]) {
                    row.append(el("td",value||"—"));
                }
                return row;
            }));
            return;
        }
        const params=new URLSearchParams({page:adminPage,q:adminQuery});
        const {records,has_more}=await api("admin/"+name+"?"+params,"GET",undefined,signal);
        if(!current()) return;
        if(!records.length&&adminPage>1) {adminPage--;return loadAdmin();}
        $("result-count").textContent=records.length?records.length+" records on this page":"No matching records";
        $("admin-pages").hidden=adminPage===1&&!has_more;
        $("admin-prev").disabled=adminPage===1;
        $("admin-next").disabled=!has_more;
        $("admin-page").textContent="Page "+adminPage;
        const header=el("tr");
        for(const column of definition.display)header.append(el("th",labelFor(column)));
        header.append(el("th","Actions"));
        $("admin-head").replaceChildren(header);
        const rows=[];
        for(const record of records) {
            const row=el("tr");
            for(const column of definition.display) {
                let value=record[column]??"—";
                if(column==="title_id")value=record.title_name||value;
                if(column==="person_id")value=record.person_name||value;
                row.append(el("td",String(value)));
            }
            const actions=el("td","","table-actions");
            if(name!=="reviews")actions.append(button("Edit",()=>editRecord(record),"text-button"));
            if(name==="titles")actions.append(button("Genres",()=>editGenres(record),"text-button"));
            if(name!=="users"||record.role!=="Admin") actions.append(button("Remove",async event=>{
                const control=event.currentTarget;
                if(!await confirmRemoval("Remove this "+name.replace(/s$/,"")+" record? Related records may also be removed."))return;
                await busy(control,async()=>{
                    await api("admin/"+name+"/"+record[definition.key],"DELETE");
                    notify("Record removed.");
                    if(state.view==="admin") await loadAdmin();
                });
            },"text-button danger"));
            row.append(actions);rows.push(row);
        }
        $("admin-rows").replaceChildren(...rows);
    } catch(error) {
        if(current()&&!signal.aborted) {
            $("result-count").textContent="Records unavailable";
            notify(error.message);
        }
    } finally {
        if(request===adminRequest) $("admin-table").removeAttribute("aria-busy");
    }
}
$("admin-resource").onchange=()=>{
    adminPage=1;
    adminQuery=$("admin-query").value="";
    loadAdmin();
};
$("quality-check").onchange=()=>loadAdmin();
$("admin-search").onsubmit=event=>{
    event.preventDefault();
    adminQuery=$("admin-query").value.trim();
    adminPage=1;
    loadAdmin();
};
$("admin-prev").onclick=()=>{adminPage--;loadAdmin();};
$("admin-next").onclick=()=>{adminPage++;loadAdmin();};
$("admin-add").onclick=()=>editRecord();
function referenceField(form,name,type,record,required,resource) {
    const person=type==="person";
    const key=person?"person_id":"title_id";
    const search=field(form,"Find "+labelFor(name).toLowerCase(),"","search");
    search.removeAttribute("name");
    const selected=record?.[key];
    const initial=selected==null?["","Choose a match"]:[selected,record[person?"person_name":"title_name"]||String(selected)];
    const select=field(form,labelFor(name),name,"text",initial[0],[initial]);
    select.required=required;
    const status=el("small","Enter a name to find matching records.");
    status.setAttribute("role","status");
    select.after(status);
    let timer, controller;
    search.oninput=()=>{
        clearTimeout(timer);
        controller?.abort();
        const q=search.value.trim();
        status.textContent=q?"Searching…":"Enter a name to find matching records.";
        if(!q) return;
        timer=setTimeout(async()=>{
            controller=new AbortController();
            const {signal}=controller;
            const params=new URLSearchParams({page:1,lookup:1,q});
            if(type==="movie") params.set("format","Movie");
            if(resource==="episodes") params.set("format","Series");
            try {
                const {records,has_more}=await api("admin/"+(person?"people":"titles")+"?"+params,"GET",undefined,signal);
                if(signal.aborted||!select.isConnected||!$("editor").open) return;
                const chosen=select.selectedOptions[0];
                const retained=chosen?.value?chosen:new Option("Choose a match","");
                select.replaceChildren(retained,...records.filter(row=>String(row[key])!==retained.value)
                    .map(row=>new Option(row.name+" (#"+row[key]+")",row[key])));
                select.value=retained.value;
                status.textContent=records.length?(has_more?"Showing 25 matches. Narrow your search for more specific results.":"Choose a match."):"No matches.";
            } catch(error) {
                if(!signal.aborted) status.textContent=error.message;
            }
        },250);
    };
}
async function editRecord(record) {
    const resource=$("admin-resource").value,definition=resources[resource],form=$("editor-form");
    $("editor-heading").textContent=(record?"Edit ":"Add ")+resource.replace(/s$/,"").replace("-"," ");
    form.replaceChildren();
    for(const [name,type] of Object.entries(definition.fields)) {
        if(["title","movie","person"].includes(type)) {
            referenceField(form,name,type,record,definition.required.includes(name),resource);
            continue;
        }
        let options;
        if(Array.isArray(type))options=type.map(value=>[value,value]);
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
            await closeDialog($("editor"));notify("Record saved.");
            if(state.view==="admin") await loadAdmin();
        }catch(problem){error.textContent=problem.message;}
        finally{setPending(submit,false);}
    };
    openDialog($("editor"));
}
async function editGenres(record) {
    try {
        const request=adminRequest;
        const genres=await api("admin/title-genres/"+record.title_id),form=$("editor-form");
        if(request!==adminRequest||state.view!=="admin"||$("editor").open) return;
        $("editor-heading").textContent="Genres for "+record.name;form.replaceChildren();
        for(const genre of genres) {
            const input=field(form,genre.genre_name,"genre_ids","checkbox",genre.genre_id);
            input.checked=genre.assigned;
        }
        const {error,submit}=formFooter(form,"Save genres");
        form.onsubmit=async event=>{
            event.preventDefault();setPending(submit,true);
            try {
                const genre_ids=new FormData(form).getAll("genre_ids").map(Number);
                await api("admin/title-genres/"+record.title_id,"PUT",{genre_ids});
                await closeDialog($("editor"));notify("Genres updated.");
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
const HOME_SHELVES={
    rated:"home-top-rated",
    latest:"home-new-releases",
    anime:"home-anime-picks",
};
let homeRequest;
let homeLoaded=false;
let featuredSelection;
function makeHomeCard(title) {
    const card=el("article","","home-card");
    const open=button("",()=>showDetails(title),"home-card-art");
    open.setAttribute("aria-label","View details for "+title.name);
    const poster=el("div","","poster");
    artwork(poster,title);
    open.append(poster);
    const copy=el("div","","home-card-copy");
    copy.append(el("p",type(title),"card-type"));
    const heading=el("h4");
    heading.append(button(title.name,()=>showDetails(title),"home-card-title"));
    const facts=el("div","","home-card-facts");
    facts.append(el("span",title.release_year||"",""),el("span",title.avg_rating?"★ "+Number(title.avg_rating).toFixed(1):"",""));
    if(title.match_score!==undefined&&title.match_score!==null) {
        facts.append(el("span","Match score "+title.match_score));
    }
    copy.append(heading,facts);
    card.append(open,copy);
    return card;
}
async function loadHome() {
    if(homeLoaded) return;
    if(homeRequest) return homeRequest;
    $("home-error").hidden=true;
    homeRequest=api("home").then(data=>{
        for(const [key,id] of Object.entries(HOME_SHELVES)) {
            const section=$(id);
            const cards=data[key];
            section.querySelector(".home-card-grid").replaceChildren(...cards.map(makeHomeCard));
            section.hidden=!cards.length;
            section.setAttribute("aria-busy","false");
        }
        const picks=data.featured.length?data.featured:data.latest.slice(0,1);
        renderFeatured(picks);
        homeLoaded=true;
    }).catch(error=>{
        $("hero").hidden=true;
        $("home-error").hidden=false;
        throw error;
    }).finally(()=>{homeRequest=null;});
    return homeRequest;
}
$("home-retry").onclick=()=>busy($("home-retry"),loadHome);
function showFeature(title) {
    if(featuredSelection===title.title_id) return;
    featuredSelection=title.title_id;
    const hero=$("hero");
    const poster=$("hero-art");
    const atmosphere=hero.querySelector(".hero-atmosphere");
    const cover=poster.firstElementChild.classList.contains("current")
        ?poster.lastElementChild:poster.firstElementChild;
    const initial=!$("featured-title").textContent;
    function showCopy() {
        const content=hero.querySelector(".hero-content");
        const previous=content.parentElement.querySelector(".hero-copy-exit");
        if(previous) {cancelMotion(previous);previous.remove();}
        if(!initial&&!reduced.matches&&window.Motion) {
            const outgoing=content.cloneNode(true);
            outgoing.querySelectorAll("[id]").forEach(node=>node.removeAttribute("id"));
            outgoing.classList.add("hero-copy-exit");
            outgoing.removeAttribute("aria-live");
            outgoing.setAttribute("aria-hidden","true");
            outgoing.inert=true;
            content.after(outgoing);
            animate(outgoing,[{opacity:1},{opacity:0}],{duration:260})?.then(()=>outgoing.remove(),()=>outgoing.remove());
        }
        $("featured-title").textContent=title.name;
        $("featured-meta").textContent=[title.release_year,type(title),...(title.genres||[]).slice(0,2)].filter(Boolean).join(" · ");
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
        animate(content,[{opacity:initial ? .35 : 0},{opacity:1}],{duration:260});
    }
    if(initial) showCopy();
    artwork(cover,title,true,imageUrl=>{
        if(featuredSelection!==title.title_id) return;
        for(const layer of poster.children) {
            layer.classList.toggle("current",layer===cover);
            layer.setAttribute("aria-hidden",String(layer!==cover));
        }
        const nextLayer=atmosphere.firstElementChild.classList.contains("current")
        ?atmosphere.lastElementChild:atmosphere.firstElementChild;
        nextLayer.style.backgroundImage=imageUrl?"url("+JSON.stringify(imageUrl)+")":"none";
        for(const layer of atmosphere.children) layer.classList.toggle("current",layer===nextLayer);
        hero.dataset.category=category(title);
        if(!initial) showCopy();
    });
}
function renderFeatured(picks) {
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
    $("hero").hidden=state.view!=="home";
    $("hero").removeAttribute("aria-busy");
    if(!$("hero").classList.contains("has-ambient-motion")) setupHeroMotion($("hero"));
    showFeature(picks[0]);
}
async function boot() {
    $("empty").hidden=true;
    skeleton($("view-loading"),true,"catalog-loading-template");
    try {
        readCatalogLocation();
        const view=locationView();
        await Promise.all([loadSession(),view==="home"?loadHome().catch(()=>{}):null]);
        if(view==="catalog") browsingContexts.set("catalog",{filter:state.filter,catalogPage,personFilter,genreFilter,
            watchStatus,facets,query:$("search").value,sort:$("sort").value,scroll:window.scrollY});
        if(view!=="home") await setView(view,{recordHistory:false});
        else if(state.user) loadContinueWatching().catch(()=>{});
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
