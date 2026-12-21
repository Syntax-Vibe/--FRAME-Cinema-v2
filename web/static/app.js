
"use strict";

const $ = id => document.getElementById(id);

const el = (tag, cls, text) => {
    const x = document.createElement(tag);
    if (cls) x.className = cls;
    if (text !== undefined) x.textContent = text;
    return x;
};

const fmt = n => Number(n).toLocaleString("fa-IR");

const genresFa = {
    "Action": "اکشن",
    "Adventure": "ماجراجویی",
    "Animation": "انیمیشن",
    "Children's": "کودک",
    "Comedy": "کمدی",
    "Crime": "جنایی",
    "Documentary": "مستند",
    "Drama": "درام",
    "Fantasy": "فانتزی",
    "Film-Noir": "نوآر",
    "Horror": "ترسناک",
    "Musical": "موزیکال",
    "Mystery": "معمایی",
    "Romance": "عاشقانه",
    "Sci-Fi": "علمی‌تخیلی",
    "Thriller": "هیجان‌انگیز",
    "War": "جنگی",
    "Western": "وسترن"
};

const tones = [
    ["#201e35", "#72517c"],
    ["#29253c", "#2e748e"],
    ["#34242b", "#b9585c"],
    ["#26332d", "#6b8567"],
    ["#2e2722", "#ad8458"],
    ["#1e2d35", "#537a92"],
    ["#372441", "#a56c9c"]
];

const state = {
    view: "discover",
    genre: "",
    page: 1,
    sort: "popular",
    online: false,
    status: {},
    request: 0,
    chat: [],
    chatBusy: false,
    chatGeneration: 0,
    detailRequest: 0
};

let saved = {};

try {
    saved = JSON.parse(
        localStorage.getItem("frame-saved") || "{}"
    ) || {};
} catch {}

if (typeof saved !== "object" || Array.isArray(saved)) {
    saved = {};
}

const key = m =>
    m.movie_id
        ? "local-" + m.movie_id
        : "imdb-" + (m.id || m.imdb_id);

const genreList = m =>
    Array.isArray(m.genres)
        ? m.genres
        : String(m.genres || "").split(", ").filter(Boolean);

const detailCache = new Map();

let activePosters = 0;
const posterJobs = [];

function safeImg(url) {
    try {
        return new URL(url).protocol === "https:" ? url : null;
    } catch {
        return null;
    }
}

async function api(path, options) {
    const r = await fetch(path, options);
    let data;

    try {
        data = await r.json();
    } catch {
        throw Error("پاسخ سرور نامعتبر بود.");
    }

    if (!r.ok) {
        throw Error(
            typeof data.detail === "string"
                ? data.detail
                : "درخواست ناموفق بود."
        );
    }

    return data;
}

let toastTimer;

function toast(msg) {
    $("toast").textContent = msg;
    $("toast").hidden = false;

    clearTimeout(toastTimer);

    toastTimer = setTimeout(() => {
        $("toast").hidden = true;
    }, 2900);
}

function updateSaved() {

    $("saved-count").textContent =
        fmt(Object.keys(saved).length);

    document.querySelectorAll(".save-btn").forEach(b => {

        const yes = !!saved[b.dataset.key];

        b.classList.toggle("saved", yes);
        b.textContent = yes ? "♥" : "♡";
        b.setAttribute("aria-pressed", String(yes));

        b.title = yes
            ? "حذف از فهرست"
            : "ذخیره برای بعد";
    });
}

function toggleSave(m) {

    const k = key(m);

    if (saved[k]) {

        delete saved[k];
        toast("از فهرست تماشا حذف شد.");

    } else {

        saved[k] = m;
        toast("به فهرست تماشا اضافه شد.");
    }

    try {
        localStorage.setItem(
            "frame-saved",
            JSON.stringify(saved)
        );
    } catch {}

    updateSaved();

    if (
        $("modal").open &&
        $("modal-title").textContent === "فهرست تماشا"
    ) {
        showWatchlist();
    }
}

function setView(view) {

    state.view = view;

    document.querySelectorAll(".view").forEach(s => {
        s.hidden = s.id !== view;
    });

    document.querySelectorAll(".nav").forEach(b => {
        b.classList.toggle(
            "active",
            b.dataset.view === view
        );
    });

    $("breadcrumb").textContent =
        view === "discover"
            ? "کشف فیلم"
            : "دستیار هوش مصنوعی";

    history.replaceState(null, "", "#" + view);

    window.scrollTo({
        top: 0,
        behavior: "smooth"
    });
}

document.querySelectorAll(".nav").forEach(b => {
    b.onclick = () => setView(b.dataset.view);
});

$("hero-ai").onclick = () => {
    setView("assistant");
};

$("explore").onclick = () => {
    $("catalog").scrollIntoView({
        behavior: "smooth"
    });
};

window.addEventListener("hashchange", () => {
    setView(
        location.hash === "#assistant"
            ? "assistant"
            : "discover"
    );
});

function modal(title, content) {

    $("modal-title").textContent = title;
    $("modal-content").replaceChildren(content);

    if (!$("modal").open) {
        $("modal").showModal();
    }
}

$("modal-close").onclick = () => {
    $("modal").close();
};

$("modal").addEventListener("click", e => {
    if (e.target === $("modal")) {
        $("modal").close();
    }
});

function enqueueDetail(id, urgent = false) {

    if (detailCache.has(id)) {
        return detailCache.get(id);
    }

    let resolve;

    const p = new Promise(r => {
        resolve = r;
    });

    detailCache.set(id, p);

    const task = { id, resolve };

    if (urgent) {
        posterJobs.unshift(task);
    } else {
        posterJobs.push(task);
    }

    pumpPosters();

    return p;
}

function pumpPosters() {

    while (activePosters < 4 && posterJobs.length) {

        const job = posterJobs.shift();

        activePosters++;

        api("/api/movies/" + job.id + "/detail")
            .then(result => {

                if (result.image_status === "error") {
                    detailCache.delete(job.id);
                }

                job.resolve(result);
            })
            .catch(() => {

                detailCache.delete(job.id);
                job.resolve({});
            })
            .finally(() => {

                activePosters--;
                pumpPosters();
            });
    }
}

function makePoster(
    m,
    {
        interactive = true,
        showRating = true,
        fetchImage = true
    } = {}
) {

    const p = el("div", "poster");

    let hash = 0;

    for (const c of m.title || "") {
        hash = (hash + c.charCodeAt(0)) % tones.length;
    }

    p.style.setProperty("--poster-bg", tones[hash][0]);
    p.style.setProperty("--flare", tones[hash][1]);

    const artwork = el("div", "poster-art");

    artwork.append(
        el("small", "", "FRAME / ARCHIVE"),
        el("b", "", m.title || "Movie"),
        el("span", "", "کاور جایگزین" + (m.year ? " · " + m.year : ""))
    );

    p.append(artwork);

    if (showRating && m.rating != null) {

        p.append(
            el(
                "span",
                "rating",
                "★ " +
                Number(m.rating).toFixed(1) +
                (m.movie_id ? "/5" : "/10")
            )
        );
    }

    function addImage(url) {

        url = safeImg(url);

        if (!url) return;

        const img = el("img");

        img.alt = "پوستر " + m.title;
        img.loading = "lazy";
        img.src = url;
        img.onerror = () => img.remove();

        p.append(img);
    }

    if (m.poster) {

        addImage(m.poster);

    } else if (
        fetchImage &&
        state.status.poster_configured &&
        m.movie_id
    ) {

        p._movie = m;
        p._addImage = addImage;

        observer.observe(p);
    }

    if (interactive) {

        p.tabIndex = 0;
        p.setAttribute("role", "button");
        p.setAttribute("aria-label", "جزئیات " + m.title);

        p.onclick = () => showDetail(m);

        p.onkeydown = e => {

            if (
                e.target === p &&
                (e.key === "Enter" || e.key === " ")
            ) {

                e.preventDefault();
                showDetail(m);
            }
        };
    }

    return p;
}

const observer = new IntersectionObserver(
    items => {

        for (const item of items) {

            if (!item.isIntersecting) continue;

            const p = item.target;

            observer.unobserve(p);

            if (p._movie) {

                enqueueDetail(p._movie.movie_id)
                    .then(d => {

                        if (p.isConnected) {
                            p._addImage(d.poster);
                        }
                    });
            }
        }
    },
    { rootMargin: "120px" }
);

function card(m) {

    const c = el("article", "movie-card");
    const p = makePoster(m);
    const save = el("button", "save-btn", "♡");

    save.dataset.key = key(m);
    save.setAttribute("aria-label", "ذخیره " + m.title);

    save.onclick = e => {
        e.stopPropagation();
        toggleSave(m);
    };

    c.append(p, save);

    const title = el("div", "card-title", m.title);

    title.title = m.title;

    const meta = [
        m.year,
        genreList(m)[0],
        m.predicted
            ? "Pred. " + m.predicted + "/5"
            : null
    ].filter(Boolean);

    c.append(
        title,
        el("div", "card-meta", meta.join(" · "))
    );

    return c;
}

function renderGrid(target, items) {

    target.replaceChildren();

    if (!items.length) {

        target.append(
            el(
                "div",
                "empty",
                "فیلمی پیدا نشد. جست‌وجوی دیگری امتحان کن."
            )
        );

        return;
    }

    items.forEach(m => {
        target.append(card(m));
    });

    updateSaved();
}

function notice(msg) {

    const n = $("catalog-notice");

    if (n) {
        n.hidden = true;
        n.textContent = "";
    }
}

async function loadMovies() {

    const request = ++state.request;
    const q = $("search").value.trim();

    $("clear-search").hidden = !q;

    $("result-label").textContent =
        "در حال جست‌وجو...";

    $("movie-grid").replaceChildren(
        el("div", "empty", "در حال بارگذاری فیلم‌ها...")
    );

    $("pagination").replaceChildren();

    notice("");

    try {

        let data;

        if (state.online) {

            if (q.length < 2) {

                $("result-label").textContent =
                    "نام فیلم را برای جست‌وجوی آنلاین وارد کنید.";

                $("movie-grid").replaceChildren(
                    el(
                        "div",
                        "empty",
                        "در این حالت فیلم‌های خارج از آرشیو نیز قابل جست‌وجو هستند."
                    )
                );

                return;
            }

            data = await api(
                "/api/online?q=" + encodeURIComponent(q)
            );

            data.total = data.items.length;

        } else {

            const query = new URLSearchParams({
                q,
                genre: state.genre,
                sort: $("sort").value,
                page: state.page,
                min_rating: $("min-rating").value,
                min_year: $("min-year").value,
                max_year: $("max-year").value
            });

            data = await api("/api/movies?" + query);
        }

        if (request !== state.request) return;

        $("result-label").textContent =
            fmt(data.total) +
            " فیلم " +
            (state.online
                ? "از جست‌وجوی IMDb"
                : "در آرشیو MovieLens");

        renderGrid($("movie-grid"), data.items);

        if (!state.online && data.pages > 1) {

            const prev = el(
                "button",
                "secondary compact",
                "صفحه قبل"
            );

            const next = el(
                "button",
                "secondary compact",
                "صفحه بعد"
            );

            prev.disabled = state.page <= 1;
            next.disabled = state.page >= data.pages;

            prev.onclick = () => {

                state.page--;
                loadMovies();

                $("catalog").scrollIntoView();
            };

            next.onclick = () => {

                state.page++;
                loadMovies();

                $("catalog").scrollIntoView();
            };

            $("pagination").append(
                prev,
                el(
                    "span",
                    "",
                    fmt(state.page) + " از " + fmt(data.pages)
                ),
                next
            );
        }

    } catch (e) {

        if (request !== state.request) return;

        $("result-label").textContent =
            "خطا در بارگذاری";

        $("movie-grid").replaceChildren(
            el("div", "empty", e.message)
        );
    }
}

function showGenres() {

    const wrap = $("genres");

    wrap.replaceChildren();

    function pill(value, label) {

        const b = el(
            "button",
            "pill" + (state.genre === value ? " active" : ""),
            label
        );

        b.onclick = () => {

            state.genre = value;
            state.page = 1;

            showGenres();
            loadMovies();
        };

        wrap.append(b);
    }

    pill("", "همه فیلم‌ها");

    for (
        const g of state.status.genres ||
        Object.keys(genresFa)
    ) {

        pill(g, genresFa[g] || g);
    }
}

let searchTimer;

$("search").oninput = () => {

    clearTimeout(searchTimer);

    state.page = 1;

    searchTimer = setTimeout(loadMovies, 280);
};

$("clear-search").onclick = () => {

    $("search").value = "";
    state.page = 1;

    loadMovies();
};

$("sort").onchange = () => {

    state.page = 1;

    loadMovies();
};

$("filter-toggle").onclick = () => {

    $("advanced").hidden = !$("advanced").hidden;
};

$("apply-filter").onclick = () => {

    if (
        Number($("min-year").value) >
        Number($("max-year").value)
    ) {

        toast("سال شروع باید کمتر از سال پایان باشد.");

        return;
    }

    state.page = 1;

    loadMovies();
};

$("toggle-online").onclick = () => {

    state.online = !state.online;
    state.page = 1;

    $("toggle-online").textContent = state.online
        ? "بازگشت به آرشیو محلی"
        : "جست‌وجوی آنلاین IMDb ↗";

    $("genres").hidden = state.online;
    $("sort").hidden = state.online;
    $("filter-toggle").hidden = state.online;
    $("advanced").hidden = true;

    loadMovies();
};

async function showDetail(m) {

    const token = ++state.detailRequest;

    const body = el("div", "modal-body");
    const layout = el("div", "detail-layout");

    const poster = makePoster(m, {
        interactive: false,
        fetchImage: false
    });

    const info = el("div", "info");

    info.append(
        el("h2", "", m.title),
        el(
            "p",
            "",
            [
                m.year,
                genreList(m)
                    .map(g => genresFa[g] || g)
                    .join("، "),
                m.rating != null
                    ? "★ " + m.rating +
                      (m.movie_id ? " / 5 MovieLens" : " / 10 IMDb")
                    : null,
                m.votes ? fmt(m.votes) + " رأی" : null
            ].filter(Boolean).join(" • ")
        )
    );

    const desc = el(
        "p",
        "",
        m.plot ||
        (
            state.status.poster_configured && m.movie_id
                ? "در حال دریافت اطلاعات..."
                : "خلاصه داستان در آرشیو محلی موجود نیست."
        )
    );

    const save = el(
        "button",
        "primary",
        saved[key(m)]
            ? "♥ حذف از فهرست"
            : "♡ ذخیره در فهرست"
    );

    save.onclick = () => {

        toggleSave(m);

        save.textContent = saved[key(m)]
            ? "♥ حذف از فهرست"
            : "♡ ذخیره در فهرست";
    };

    const imdb = el("a", "secondary", "IMDb ↗");

    imdb.target = "_blank";
    imdb.rel = "noopener noreferrer";

    imdb.href =
        (m.imdb_id || m.id) &&
        /^tt\d+$/.test(m.imdb_id || m.id)
            ? "https://www.imdb.com/title/" +
              (m.imdb_id || m.id) + "/"
            : "https://www.imdb.com/find/?q=" +
              encodeURIComponent(m.title);

    const ask = el(
        "button",
        "secondary",
        "✦ فیلم مشابه"
    );

    ask.onclick = () => {

        $("modal").close();

        setView("assistant");

        $("prompt").value =
            "فیلم‌هایی شبیه " +
            m.title +
            " در ژانر " +
            genreList(m).join(", ") +
            " پیشنهاد بده.";

        $("prompt").focus();
    };

    info.append(desc, save, imdb, ask);

    layout.append(poster, info);

    body.append(layout);

    modal("جزئیات فیلم", body);

    if (
        state.status.poster_configured &&
        m.movie_id
    ) {

        const d = await enqueueDetail(
            m.movie_id,
            true
        );

        if (
            token !== state.detailRequest ||
            !$("modal").open
        ) return;

        desc.textContent =
            d.plot || "خلاصه داستان در دسترس نیست.";

        if (d.poster) {

            layout.replaceChild(
                makePoster(
                    { ...m, poster: d.poster },
                    {
                        interactive: false,
                        fetchImage: false
                    }
                ),
                poster
            );
        }

        if (
            d.imdb_id &&
            /^tt\d+$/.test(d.imdb_id)
        ) {

            imdb.href =
                "https://www.imdb.com/title/" +
                d.imdb_id + "/";
        }
    }
}

function showWatchlist() {

    const body = el("div", "modal-body");

    const grid = el(
        "div",
        "movie-grid watch-grid"
    );

    body.append(
        el(
            "p",
            "",
            fmt(Object.keys(saved).length) +
            " فیلم ذخیره شده روی این مرورگر."
        ),
        grid
    );

    modal("فهرست تماشا", body);

    renderGrid(grid, Object.values(saved));
}

$("watchlist-button").onclick = showWatchlist;

function appendBubble(role, content, warning) {

    $("chat-welcome")?.remove();

    const b = el("div", "bubble " + role);

    b.append(
        el(
            "span",
            "role",
            role === "user" ? "شما" : "FRAME"
        ),
        el("div", "", content)
    );

    if (warning) {
        b.append(el("span", "warn", warning));
    }

    $("messages").append(b);

    $("messages").scrollTop =
        $("messages").scrollHeight;

    return b;
}

function showRecs(items, label) {

    $("ai-results-title").textContent = label;
    $("ai-results-wrap").hidden = false;

    renderGrid($("ai-results"), items);
}

const initialWelcome =
    $("chat-welcome").cloneNode(true);

function bindPrompts() {

    document.querySelectorAll("[data-prompt]")
        .forEach(b => {

            b.onclick = () => {

                $("prompt").value = b.dataset.prompt;

                sendChat();
            };
        });
}

bindPrompts();

async function sendChat() {

    const prompt = $("prompt").value.trim();

    if (!prompt || state.chatBusy) return;

    state.chatBusy = true;

    const generation = state.chatGeneration;

    $("send").disabled = true;
    $("prompt").value = "";

    state.chat.push({
        role: "user",
        content: prompt
    });

    appendBubble("user", prompt);

    const loading = appendBubble(
        "assistant",
        "در حال پیدا کردن فیلم‌های مناسب…"
    );

    try {

        const data = await api("/api/chat", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({

                messages: state.chat.slice(-24),

                saved: Object.values(saved)
                    .filter(m => m.movie_id)
                    .map(m => m.movie_id)
                    .slice(0, 100)
            })
        });

        if (
            generation !== state.chatGeneration
        ) return;

        loading.remove();

        state.chat.push({
            role: "assistant",
            content: data.answer.slice(0, 4000)
        });

        appendBubble(
            "assistant",
            data.answer,
            data.mode === "local"
                ? "پیشنهاد از آرشیو فیلم‌ها"
                : ""
        );

        showRecs(
            data.items,
            "پیشنهادهای سینمایی"
        );

    } catch (e) {

        if (
            generation !== state.chatGeneration
        ) return;

        loading.remove();

        appendBubble(
            "assistant",
            "در دریافت پاسخ مشکلی پیش آمد. دوباره تلاش کن."
        );

        state.chat.pop();

    } finally {

        if (
            generation === state.chatGeneration
        ) {

            state.chatBusy = false;
            $("send").disabled = false;
            $("prompt").focus();
        }
    }
}

$("chat-form").onsubmit = e => {

    e.preventDefault();

    sendChat();
};

$("prompt").onkeydown = e => {

    if (e.key === "Enter" && !e.shiftKey) {

        e.preventDefault();

        sendChat();
    }
};

$("new-chat").onclick = () => {

    state.chatGeneration++;
    state.chatBusy = false;
    state.chat = [];

    $("messages").replaceChildren(
        initialWelcome.cloneNode(true)
    );

    bindPrompts();

    $("ai-results-wrap").hidden = true;
    $("send").disabled = false;
    $("prompt").value = "";
};

$("profile-recs").onclick = async () => {

    const id = Number($("profile-id").value);

    if (
        !Number.isInteger(id) ||
        id < 1 ||
        id > 943
    ) {

        toast("شناسه معتبر بین ۱ تا ۹۴۳ وارد کنید.");

        return;
    }

    const b = $("profile-recs");

    b.disabled = true;
    b.textContent = "در حال محاسبه...";

    try {

        const data = await api(
            "/api/recommend/" + id
        );

        showRecs(
            data.items,
            "پیشنهادهای کاربر " + fmt(id)
        );

        $("ai-results-wrap").scrollIntoView({
            behavior: "smooth"
        });

    } catch (e) {

        toast(e.message);

    } finally {

        b.disabled = false;

        b.textContent = "پیشنهاد اختصاصی ←";
    }
};

async function init() {

    updateSaved();

    setView(
        location.hash === "#assistant"
            ? "assistant"
            : "discover"
    );

    try {

        state.status = await api("/api/status");

        $("chat-mode").textContent =
            state.status.ai_configured
                ? "دستیار هوشمند آنلاین"
                : "دستیار سینمایی — آرشیو محلی";

        if (state.status.ai_configured) {

            document.querySelector(
                ".chat-status-light"
            ).style.background = "#63d69b";
        }

    } catch (e) {

        toast("ارتباط با سرور برقرار نشد.");
    }

    showGenres();

    loadMovies();
}

init();
