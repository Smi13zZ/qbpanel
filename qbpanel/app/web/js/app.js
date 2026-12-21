/* qbpanel - application logic (Vue 3, in-DOM template) */
(function () {
  "use strict";

  const FMT = window.QBP_FMT;
  const CHART = window.QBP_CHART;
  const I18N = window.QBP_I18N;

  /* ---------- inline svg icons (lucide-style, 1.8px stroke) ---------- */
  const S = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"';
  const svg = (body, size) =>
    '<svg width="' + (size || 18) + '" height="' + (size || 18) + '" viewBox="0 0 24 24" ' + S + '>' + body + '</svg>';

  const ICONS = {
    dash: svg('<rect x="3" y="3" width="7.5" height="9" rx="1.6"/><rect x="13.5" y="3" width="7.5" height="5.5" rx="1.6"/><rect x="13.5" y="12" width="7.5" height="9" rx="1.6"/><rect x="3" y="15.5" width="7.5" height="5.5" rx="1.6"/>'),
    torrents: svg('<path d="M4 6h16M4 12h16M4 18h10"/>'),
    servers: svg('<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7.5 7.5h.01M7.5 16.5h.01"/>'),
    stats: svg('<path d="M4 19V5"/><path d="M4 19h16"/><path d="M8 16l3-4 3 2 4-6"/>'),
    logs: svg('<path d="M5 3h10l4 4v14H5z"/><path d="M15 3v4h4"/><path d="M8 12h8M8 16h5"/>'),
    settings: svg('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>'),
    menu: svg('<path d="M4 7h16M4 12h16M4 17h16"/>'),
    sun: svg('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    moon: svg('<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>'),
    monitor: svg('<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>'),
    lang: svg('<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="m22 22-5-10-5 10"/><path d="M14 18h6"/>'),
    globe: svg('<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a15 15 0 0 1 0 18a15 15 0 0 1 0-18z"/>', 14),
    collapse: svg('<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/><path d="m16 15-3-3 3-3"/>'),
    expand: svg('<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/><path d="m14 9 3 3-3 3"/>'),
    refresh: svg('<path d="M20 11A8 8 0 0 0 6.3 6.3L4 8.5"/><path d="M4 4v4.5h4.5"/><path d="M4 13a8 8 0 0 0 13.7 4.7L20 15.5"/><path d="M20 20v-4.5h-4.5"/>'),
    plus: svg('<path d="M12 5v14M5 12h14"/>', 16),
    down: svg('<path d="M12 4v14"/><path d="M6 13l6 6 6-6"/>', 16),
    up: svg('<path d="M12 20V6"/><path d="M6 11l6-6 6 6"/>', 16),
    list: svg('<path d="M8 6h12M8 12h12M8 18h12"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>'),
    hdd: svg('<rect x="3" y="5" width="18" height="6" rx="1.6"/><rect x="3" y="13" width="18" height="6" rx="1.6"/><path d="M7 8h.01M7 16h.01"/>', 16),
    play: svg('<path d="M7 5l12 7-12 7z"/>', 15),
    pause: svg('<path d="M9 5v14M15 5v14"/>', 15),
    trash: svg('<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/>', 15),
    close: svg('<path d="M6 6l12 12M18 6L6 18"/>'),
    spark: svg('<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M18 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>', 20),
    bell: svg('<path d="M6 8a6 6 0 1 1 12 0c0 5 2 6 2 6H4s2-1 2-6"/><path d="M10.3 20a2 2 0 0 0 3.4 0"/>', 18),
    arrowRight: svg('<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>', 20),
    sortAsc: svg('<path d="M12 19V5"/><path d="M6 11l6-6 6 6"/>', 16),
    sortDesc: svg('<path d="M12 5v14"/><path d="M6 13l6 6 6-6"/>', 16),
    download: svg('<path d="M12 3v12"/><path d="m7 11 5 5 5-5"/><path d="M4 20h16"/>', 16),
    rocket: svg('<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 6.5-6 9a22.35 22.35 0 0 1-3.95 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>'),
    folder: svg('<path d="M3 7a2 2 0 0 1 2-2h3.6l2 2.5H19a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>', 16),
  };

  const TRACKER_STATUS = { 0: "—", 1: "…", 2: "OK", 3: "…", 4: "!" };
  const THEME_ORDER = ["dark", "light", "system"];

  /* The global speed-limit boxes are edited in kB/s or MB/s - only these two
     units, 1024-based like qBittorrent's own WebUI. qB itself stores bytes/s,
     so every read/write goes through bytesToUnit() / unitToBytes(). */
  const LIMIT_UNITS = { kB: 1024, MB: 1024 * 1024 };

  /* how many backup rows stay visible before the list scrolls; mirrors the
     5-row viewport pinned by .bscroll in style.css */
  const BACKUP_ROWS = 5;

  /* 投递记录固定露出 5 条，其余在卡片里滚动。行高随正文行数与错误原因变化，
     所以按真实高度量（measureNotifyLog），写死 max-height 会露出半行。 */
  const NOTIFY_LOG_ROWS = 5;
  const NOTIFY_LOG_GAP = 8;

  /* 页面打开期间多久刷新一次版本状态。服务端自己每小时也会检查，这里只负责
     让已经开着的那一页跟上，两个频率互不干扰。 */
  const UPDATE_CHECK_MS = 30 * 60 * 1000;

  /* 渠道类型 -> 表单字段。后端 /api/notify 的 typeMeta 优先使用，这份表只在
     后端没下发（老版本）时兜底；example 是输入框的示例占位文案。
     labelKey / hintKey 指向 i18n，缺失时回落到后端给的显示名。 */
  const CHANNEL_FIELDS = {
    bark: [
      { name: "server", labelKey: "notify.f.barkServer", example: "https://api.day.app" },
      { name: "key", labelKey: "notify.f.barkKey", secret: true },
    ],
    serverchan: [
      { name: "sendkey", labelKey: "notify.f.sendkey", hintKey: "notify.f.sendkeyHint", secret: true },
    ],
    pushplus: [
      { name: "token", labelKey: "notify.f.token", secret: true },
    ],
    wxpusher: [
      { name: "app_token", labelKey: "notify.f.appToken", secret: true },
      { name: "uids", labelKey: "notify.f.uids", example: "UID_xxx, UID_yyy" },
      { name: "topics", labelKey: "notify.f.topics", example: "1234, 5678" },
    ],
    telegram: [
      { name: "bot_token", labelKey: "notify.f.botToken", hintKey: "notify.f.botTokenHint", secret: true },
      { name: "chat_id", labelKey: "notify.f.chatId", hintKey: "notify.f.chatIdHint", example: "-1001234567890" },
      { name: "api_base", labelKey: "notify.f.apiBase", hintKey: "notify.f.apiBaseHint", example: "https://api.telegram.org" },
    ],
    wecom: [
      { name: "key", labelKey: "notify.f.wecomKey", hintKey: "notify.f.wecomKeyHint", secret: true },
    ],
    dingtalk: [
      /* url 里带着 access_token，后端也把它当密钥字段（不回显），这里保持一致 */
      { name: "url", labelKey: "notify.f.url", hintKey: "notify.f.dingtalkUrlHint", secret: true,
        example: "https://oapi.dingtalk.com/robot/send?access_token=..." },
      { name: "secret", labelKey: "notify.f.secret", hintKey: "notify.f.secretHint", secret: true },
    ],
    slack: [
      { name: "url", labelKey: "notify.f.url", hintKey: "notify.f.slackUrlHint", secret: true,
        example: "https://hooks.slack.com/services/..." },
    ],
    webhook: [
      { name: "url", labelKey: "notify.f.url", example: "https://example.com/hook" },
      { name: "headers", labelKey: "notify.f.headers", hintKey: "notify.f.headersHint", secret: true,
        multiline: true, example: "Authorization: Bearer xxx" },
    ],
  };

  /* 所有内置字段名，用来给新建表单先铺好空值：切换渠道类型时已填的内容不会丢 */
  const CHANNEL_FIELD_NAMES = (function () {
    const seen = {};
    const out = [];
    Object.keys(CHANNEL_FIELDS).forEach(function (type) {
      CHANNEL_FIELDS[type].forEach(function (d) {
        if (seen[d.name]) return;
        seen[d.name] = true;
        out.push(d.name);
      });
    });
    return out;
  })();

  /* typeMeta 的 labels / hints 可能是摊平后的当前语言字符串，也可能是 {zh,en}
     两份。后者能让面板切语言时立刻跟着变，不必重新请求接口。 */
  function metaText(entry, lang) {
    if (entry && typeof entry === "object") {
      const k = lang === "en" ? "en" : "zh";
      return entry[k] || entry.zh || entry.en || "";
    }
    return typeof entry === "string" ? entry : "";
  }

  /* i18n 查不到时 t() 会原样返回 key，这里用于区分「有文案」和「没有文案」 */
  function i18nOrEmpty(t, key) {
    if (!key) return "";
    const s = t(key);
    return s === key ? "" : s;
  }

  function fmtNum(n) {
    n = Number(n) || 0;
    return n.toLocaleString();
  }

  Vue.createApp({
    data: function () {
      return {
        fmt: Object.assign({}, FMT, { fmtNum: fmtNum }),

        loaded: false,
        busy: false,
        navOpen: false,
        view: "dash",
        collapsed: false,
        lang: "zh",
        theme: "dark",
        themeOverride: "",

        qbVersion: "",
        appVersion: "1.0.0",

        servers: [],
        currentId: "",
        serverState: {},
        connected: false,
        connError: "",

        torrents: [],
        stats: {},

        search: "",
        filter: "all",
        filters: ["all", "downloading", "seeding", "paused", "error"],
        sortKeys: ["added_on", "name", "size", "progress", "dlspeed", "upspeed", "ratio", "eta"],
        sortKey: "added_on",
        sortAsc: false,
        selection: [],

        detail: null,
        detailTab: "general",
        detailTabs: ["general", "files", "trackers", "peers"],
        props: null,
        propsLoading: false,
        files: [],
        filesLoading: false,
        trackers: [],
        trackersLoading: false,
        peers: [],
        peersLoading: false,

        addOpen: false,
        addTab: "link",
        addForm: { urls: "", savepath: "", category: "", tags: "", paused: false, file: null },

        serverForm: null,
        serverTestMsg: "",

        limitOpen: false,
        limitForm: { dl: 0, up: 0 },
        limitFormUnit: { dl: "kB", up: "kB" },

        /* what the user typed in the two global limit boxes, interpreted in
           limitUnit; converted to bytes/s only when applying */
        limitUnit: { dl: "kB", up: "kB" },
        limitValue: { dl: 0, up: 0 },

        confirmBox: null,
        toasts: [],

        settings: {
          theme: "dark",
          theme_mode: "dark",
          lang: "zh",
          collapsed: false,
          refresh_ms: 2000,
          confirm_delete: true,
          auto_backup_enabled: false,
          auto_backup_interval_hours: 24,
          auto_backup_retention_days: 30,
        },
        prefs: {},

        isMobile: false,
        autoStatus: {},
        autoForm: { enabled: false, interval: 24, retention: 30 },
        backupFile: null,
        backupsVisible: BACKUP_ROWS,

        /* settings is a sectioned work bar now - one card group at a time */
        settingsTab: "panel",
        storageData: { items: [], total: 0, updates: [] },
        storageLoading: false,
        storageBusy: "",
        updateInfo: null,
        // 更新代理：界面草稿，保存后由后端收敛过的值回填。
        updateProxy: "", updateProxySaving: false,
        // GitHub Token 同理。这两个字段原先只在 init / 保存里赋值、没在 data 里
        // 声明，未声明的属性不是响应式的 —— 输入框能不能显示出已保存的 token
        // 全看运气。声明在这里，v-model 才有可追踪的来源。
        updateToken: "", updateTokenSaving: false,
        // 顶栏刷新按钮的旋转状态。必须在 data() 里声明：未声明的属性不是
        // 响应式的，改了 class 也不会重绘（这个坑在 updateToken 上踩过）。
        refreshSpin: false,
        updateError: "",
        updateChecking: false,
        updateBanner: true,
        updateInstalling: false,
        updateInstallVersion: "",
        updateProgressDone: 0,
        updateProgressTotal: 0,
        updateInstallDetail: "",
        /* tail of update/install.log, straight from /api/update/status. The
           server has always sent it; the card only had a one-line error to
           show, which left the actual reason unreachable without SSH. */
        updateInstallLog: "",
        /* 本次尝试的编号（服务端下发）与「安装脚本手上有没有回滚包」。前者让
           重试时能忽略上一次留下的失败状态，后者决定失败提示要不要说「已回滚」。 */
        updateAttempt: 0,
        /* 阶段单调性只在同一轮尝试内成立：attempt 变了就整体重置，
           否则上一轮停在 installing、这一轮从 checking 开始会被判成后退。 */
        updateMonoAttempt: -1,
        /* 自动重试刷新超过 10 次后放出的自救按钮 */
        updateReloadReady: false,
        updateRollbackReady: false,
        /* 失败提示要同时出现在设置页和全局横幅：从概览页点的「一键更新」失败后，
           用户当时不在设置页，原先一个字都看不到。 */
        updateFailText: "",
        updateTimer: null,

        /* notifications */
        notifyCfg: { enabled: false, on_complete: true, on_update: true },
        notifyChannels: [],
        /* 兜底的九种类型；后端下发 types 时以接口为准 */
        notifyTypes: ["bark", "serverchan", "pushplus", "wxpusher", "telegram", "wecom", "dingtalk", "slack", "webhook"],
        /* 后端给的类型元数据：{类型: {label_zh,label_en,fields,secrets,labels,hints}}。
           老版本没有这个字段时留空，表单退回到 CHANNEL_FIELDS 内置的那份。 */
        notifyTypeMeta: {},
        /* 上次成功发起版本检查的时间戳。不用 _ 开头的名字：Vue 里下划线开头的
           data key 不会暴露到模板。 */
        lastUpdateCheckAt: 0,
        channelForm: null,
        savingChannel: false,
        testingChannel: "",
        /* delivery records: newest first, mirrors var/notify-log.json */
        notifyLog: [],
        notifyLogTotal: 0,
        notifyLogMax: 200,
        notifyLogLoading: false,
        notifyLogFilter: "all",
        clearingNotifyLog: false,
        notifyLogHeight: 0,

        logs: [],
        logsLoading: false,
        logLevel: "normal",
        logLevels: ["normal", "info", "warning", "critical"],
        logAuto: false,

        /* mobile-only action-sheet picker that replaces the OS-native select
           popover on phones (the popover renders off-brand here and rows are
           hard to tap). set in openPicker(), cleared in closePicker().
           Named `pickerState` (not `_picker`) because keys prefixed with _
           are internal-only and don't reach the template. */
        pickerState: null,
      };
    },

    computed: {
      /* Progress bar state. A percentage is only shown when the server told us
         the total size; otherwise the overlay uses an indeterminate stripe. */
      updateProgressKnown: function () {
        return this.updateProgressTotal > 0;
      },
      /* Straight percentage of the bytes the server has received: the bar hits
         100 the moment the download finishes. No artificial ceiling - a real
         100% is honest and the install phase simply keeps it there. */
      updateProgressPct: function () {
        if (!this.updateProgressTotal) return 0;
        const raw = (this.updateProgressDone / this.updateProgressTotal) * 100;
        return Math.round(Math.max(0, Math.min(100, raw)));
      },
      navItems: function () {
        const t = this.t;
        return [
          { id: "dash", icon: "dash", key: "nav.overview", label: t("nav.overview") },
          { id: "torrents", icon: "torrents", key: "nav.torrents", label: t("nav.torrents") },
          { id: "servers", icon: "servers", key: "nav.servers", label: t("nav.servers") },
          { id: "stats", icon: "stats", key: "nav.stats", label: t("nav.stats") },
          { id: "logs", icon: "logs", key: "nav.logs", label: t("nav.logs") },
          { id: "settings", icon: "settings", key: "nav.settings", label: t("nav.settings") },
        ];
      },
      pageTitle: function () {
        const item = this.navItems.filter((n) => n.id === this.view)[0];
        return item ? item.label : "qbpanel";
      },
      /* Sections of the settings page. The downloader section only exists when
         at least one downloader is configured, so the bar never offers a
         section that would render an empty page. */
      settingsTabs: function () {
        const t = this.t;
        const out = [
          { id: "panel", label: t("settings.tab.panel") },
          { id: "maintenance", label: t("settings.tab.maintenance") },
          { id: "storage", label: t("settings.tab.storage") },
          { id: "notify", label: t("settings.tab.notify") },
          { id: "update", label: t("settings.tab.update") },
        ];
        if (this.servers.length) out.splice(1, 0, { id: "downloader", label: t("settings.tab.downloader") });
        return out;
      },
      updateNew: function () {
        return !!(this.updateInfo && this.updateInfo.has_update);
      },
      /* Release notes arrive as Markdown. Previously this stripped the syntax
         and showed plain text, which threw away the structure that makes a
         changelog readable. md.js renders it, escaping the whole body first so
         a hostile release body cannot inject anything. */
      // 配额那一行：后端从 x-ratelimit-* 抓到 quota 挂在 updateInfo 上。
      // 取词一律走 this.t：模块作用域里没有 t()，写成裸 t(...) 会抛
      // ReferenceError，而这个 getter 在模板里，异常会把整棵树卸载掉。
      quotaText: function () {
        const q = (this.updateInfo && this.updateInfo.quota) || {};
        /* 没拿到额度数字时不写「—/undefined」，但也不能整行消失：
           这一行是「token 有没有生效」的唯一线索，消失会让人以为功能没了。
           分三种情况说清楚 —— token 无效、还没查过、确实读不到。 */
        if (q.auth_invalid) {
          /* GitHub 回 401 时响应头里没有 x-ratelimit-*，额度必然是空的。
             这是唯一能行动的一种：告诉用户去把 Token 重填一遍，而不是
             「暂时读不到」（那句听着像等一会儿就好）。 */
          return this.t("update.quotaAuthInvalid");
        }
        if (q.limit === undefined && q.remaining === undefined) {
          if (q.authenticated === undefined) return "";
          return this.t("update.quotaUnknown", {
            mode: q.authenticated ? this.t("update.quotaAuthed") : this.t("update.quotaAnon"),
          });
        }
        return this.t("update.quotaLine", {
          remaining: q.remaining === undefined ? "—" : q.remaining,
          limit: q.limit === undefined ? "—" : q.limit,
          mode: q.authenticated ? this.t("update.quotaAuthed") : this.t("update.quotaAnon"),
        });
      },

      updateNotes: function () {
        // 优先 notes_md：走发布订阅源兜底时，notes 是给推送用的摊平文本
        // （加粗、列表标记都被去掉了），拿它渲染等于丢了排版。
        const raw = (this.updateInfo &&
          (this.updateInfo.notes_md || this.updateInfo.notes)) || "";
        if (!raw) return "";
        if (window.MD) return window.MD.render(raw);
        return String(raw)
          .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
          .replace(/\r?\n/g, "<br>");
      },
      themeMode: function () {
        return this.themeOverride || this.settings.theme_mode || "dark";
      },
      themeIcon: function () {
        const m = this.themeMode;
        return m === "dark" ? "moon" : m === "light" ? "sun" : "monitor";
      },
      themeTooltip: function () {
        const m = this.themeMode;
        const next = THEME_ORDER[(THEME_ORDER.indexOf(m) + 1) % THEME_ORDER.length];
        return this.t("side.theme." + next);
      },
      torrentCount: function () {
        return this.torrents.length;
      },
      counts: function () {
        let active = 0, seeding = 0, paused = 0;
        this.torrents.forEach(function (t) {
          if (FMT.isActive(t)) active++;
          else if (FMT.isSeeding(t)) seeding++;
          if (FMT.isPaused(t)) paused++;
        });
        return { active: active, seeding: seeding, paused: paused };
      },
      filteredTorrents: function () {
        const self = this;
        const q = this.search.trim().toLowerCase();
        let list = this.torrents.filter(function (t) {
          if (q && (t.name || "").toLowerCase().indexOf(q) < 0 &&
              (t.category || "").toLowerCase().indexOf(q) < 0) return false;
          switch (self.filter) {
            case "downloading": return FMT.isActive(t);
            case "seeding": return FMT.isSeeding(t);
            case "paused": return FMT.isPaused(t);
            case "error": return FMT.isError(t);
            default: return true;
          }
        });
        const key = this.sortKey;
        const dir = this.sortAsc ? 1 : -1;
        list.sort(function (a, b) {
          let x = a[key], y = b[key];
          if (key === "name") return String(x || "").localeCompare(String(y || "")) * dir;
          return ((Number(x) || 0) - (Number(y) || 0)) * dir;
        });
        return list;
      },
      visibleTorrents: function () {
        return this.filteredTorrents;
      },
      allSelected: function () {
        return this.visibleTorrents.length > 0 && this.selection.length === this.visibleTorrents.length;
      },
      selectedTorrents: function () {
        const set = {};
        this.selection.forEach(function (h) { set[h] = true; });
        return this.torrents.filter(function (t) { return set[t.hash]; });
      },
      statusSegments: function () {
        let dl = 0, sd = 0, pa = 0, er = 0, ot = 0;
        this.torrents.forEach(function (t) {
          if (FMT.isError(t)) er++;
          else if (FMT.isActive(t)) dl++;
          else if (FMT.isSeeding(t)) sd++;
          else if (FMT.isPaused(t)) pa++;
          else ot++;
        });
        const t = this.t;
        const out = [
          { label: t("torrents.filter.downloading"), value: dl, color: CHART.cssVar("--dl", "#2563eb") },
          { label: t("torrents.filter.seeding"), value: sd, color: CHART.cssVar("--ok", "#16a34a") },
          { label: t("torrents.filter.paused"), value: pa, color: CHART.cssVar("--idle", "#a3a3a3") },
          { label: t("torrents.filter.error"), value: er, color: CHART.cssVar("--danger", "#e7000b") },
        ];
        if (ot) out.push({ label: "—", value: ot, color: CHART.cssVar("--warn", "#f59e0b") });
        return out;
      },
      categorySegments: function () {
        const m = {};
        this.torrents.forEach(function (t) {
          const c = t.category || "";
          m[c] = (m[c] || 0) + (Number(t.size) || 0);
        });
        return Object.keys(m).map(function (k) { return { label: k, value: m[k] }; })
          .sort(function (a, b) { return b.value - a.value; }).slice(0, 8);
      },
      maxCategory: function () {
        return this.categorySegments.reduce(function (a, c) { return Math.max(a, c.value); }, 1);
      },
      recent: function () {
        return this.torrents.slice().sort(function (a, b) {
          return (b.added_on || 0) - (a.added_on || 0);
        }).slice(0, 5);
      },
      notifyLogShown: function () {
        const f = this.notifyLogFilter;
        if (f === "ok") return this.notifyLog.filter(function (r) { return r.ok; });
        if (f === "fail") return this.notifyLog.filter(function (r) { return !r.ok; });
        return this.notifyLog;
      },
      notifyLogFailed: function () {
        return this.notifyLog.filter(function (r) { return !r.ok; }).length;
      },
      /* 当前编辑渠道的表单元数据：后端 typeMeta 优先，没有就退到内置表。
         两种来源都摊平成同一种形状，模板只管 v-for 渲染，不再为每种渠道
         各写一段 template。 */
      channelFields: function () {
        const form = this.channelForm;
        if (!form) return [];
        const lang = this.lang;
        const t = this.t;
        const meta = this.notifyTypeMeta[form.type] || null;
        const fallback = CHANNEL_FIELDS[form.type] || [];

        if (meta && meta.fields && meta.fields.length) {
          const secrets = meta.secrets || [];
          const labels = meta.labels || {};
          const hints = meta.hints || {};
          return meta.fields.map(function (name) {
            const builtin = fallback.filter(function (d) { return d.name === name; })[0] || null;
            /* 后端只给当前语言，切换语言后要能立刻变：优先 labels_i18n 的双语表 */
            const biLabel = metaText((meta.labels_i18n || {})[name], lang);
            const biHint = metaText((meta.hints_i18n || {})[name], lang);
            const label = biLabel || metaText(labels[name], lang)
              || i18nOrEmpty(t, builtin && builtin.labelKey) || name;
            const hint = biHint || metaText(hints[name], lang)
              || i18nOrEmpty(t, builtin && builtin.hintKey);
            return {
              name: name,
              label: label,
              secret: secrets.indexOf(name) >= 0 || !!(builtin && builtin.secret),
              hint: hint,
              multiline: !!(builtin && builtin.multiline) || name === "headers",
              example: (builtin && builtin.example) || "",
            };
          });
        }

        /* 兜底：老后端没有 typeMeta，用内置字段表 + i18n 文案渲染 */
        return fallback.map(function (d) {
          return {
            name: d.name,
            label: i18nOrEmpty(t, d.labelKey) || d.name,
            secret: !!d.secret,
            hint: i18nOrEmpty(t, d.hintKey),
            multiline: !!d.multiline,
            example: d.example || "",
          };
        });
      },
    },

    watch: {
      logAuto: function (v) { if (v) this.loadLogs(); },
      filter: function () { this.selection = []; },
      /* the logs page reads the *active* downloader through the proxy, so a
         server switch has to drop the old list and pull the new one - keeping
         the previous server's lines on screen was the bug. */
      currentId: function () {
        if (this.view !== "logs") return;
        this.resetLogs();
        this.loadLogs();
      },
      settingsTab: function (v) {
        if (v === "update" && !this.updateInfo) this.checkUpdate(false);
        if (v === "notify") this.loadNotify();
        if (v === "storage") this.loadStorage();
      },
      notifyLogFilter: function () { this.$nextTick(this.measureNotifyLog); },
      lang: function () { this.$nextTick(this.measureNotifyLog); },
      "channelForm.type": function (type) {
        if (!type) return;
        this.ensureChannelFields(type);
        const f = this.channelForm;
        if (!f || !f.origType) return;
        /* 切回原来的类型，把它的「已保存」标记还回去；换成别的类型就清空，
           避免拿着别的渠道的标记在不相干的字段上显示「已保存」 */
        f.secretSet = f.origType === type ? Object.assign({}, f.secretSetOrig || {}) : {};
      },
    },

    mounted: function () {
      this.init();
      this._sparkTimer = setInterval(this.sparkTick, 1000);
      this._onResize = () => { this.drawCharts(); this.measureNotifyLog(); };
      window.addEventListener("resize", this._onResize);
      this._mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
      if (this._mq) {
        this._onScheme = () => { if (this.themeMode === "system") this.applyTheme(); };
        if (this._mq.addEventListener) this._mq.addEventListener("change", this._onScheme);
        else if (this._mq.addListener) this._mq.addListener(this._onScheme);
      }
      /* 页面开着的时候也要能自己跟上版本：定时轮询 + 切回标签页时按需补查，
         二者都只走缓存检查（checkUpdate(false)），不额外打发布接口。 */
      this._updateTimer = setInterval(() => { this.checkUpdate(false); }, UPDATE_CHECK_MS);
      this._onVisibility = () => {
        if (document.hidden) return;
        const since = Date.now() - (this.lastUpdateCheckAt || 0);
        if (since >= UPDATE_CHECK_MS) this.checkUpdate(false);
      };
      document.addEventListener("visibilitychange", this._onVisibility);

      this._mmq = window.matchMedia ? window.matchMedia("(max-width: 640px)") : null;
      if (this._mmq) {
        this._onViewport = () => { this.isMobile = !!this._mmq.matches; };
        this._onViewport();
        if (this._mmq.addEventListener) this._mmq.addEventListener("change", this._onViewport);
        else if (this._mmq.addListener) this._mmq.addListener(this._onViewport);
      }
    },

    beforeUnmount: function () {
      clearInterval(this._sparkTimer);
      clearInterval(this._updateTimer);
      document.removeEventListener("visibilitychange", this._onVisibility);
      window.removeEventListener("resize", this._onResize);
      if (this._mq && this._onScheme) {
        if (this._mq.removeEventListener) this._mq.removeEventListener("change", this._onScheme);
        else if (this._mq.removeListener) this._mq.removeListener(this._onScheme);
      }
      if (this._mmq && this._onViewport) {
        if (this._mmq.removeEventListener) this._mmq.removeEventListener("change", this._onViewport);
        else if (this._mmq.removeListener) this._mmq.removeListener(this._onViewport);
      }
    },

    methods: {

      // ---- 更新代理 ----

      // 只作用于「查新版本」与「下载更新包」。单独一条接口，

      // 不走整份 draft 保存：改代理不该连带提交别的设置。

      // ---- GitHub Token ----
      // 匿名额度按出口 IP 计（60/小时），共享出口常抢不到；带 token 是 5000/小时。
      // token 只发给 api.github.com，不带去代理或下载地址。
      saveUpdateToken: async function () {
        if (this.updateTokenSaving) return;
        this.updateTokenSaving = true;
        try {
          // API.saveSettings 自己就会包一层 {settings: …}，这里不能再包，
          // 否则会往配置里多存一个名叫 settings 的嵌套键。
          const r = await window.API.saveSettings({ update_token: this.updateToken });
          if (r && r.settings) this.settings = r.settings;
          // 后端会去掉首尾空白（粘过来的 token 常带换行），以返回值为准
          this.updateToken = String((this.settings && this.settings.update_token) || "");
          this.toast(this.t(this.updateToken ? "update.tokenSaved" : "update.tokenCleared"));
          // 换了 token，配额也变了：强制重查一次让显示跟上
          this.checkUpdate(true);
        } catch (e) {
          /* 后端拒绝保存时会回一个语言中立的码；直接显示码用户看不懂，
             显示中文又没法跟着界面语言走。按码翻译一次，认不出来才回落原文。 */
          const msg = String(e.message || e);
          this.toast(msg === "tokenInvalid" ? this.t("update.tokenInvalid") : msg, "err");
        } finally {
          this.updateTokenSaving = false;
        }
      },

      clearUpdateToken: async function () {
        this.updateToken = "";
        await this.saveUpdateToken();
      },

      saveUpdateProxy: async function () {

        if (this.updateProxySaving) return;

        this.updateProxySaving = true;

        try {

          // 同上：API.saveSettings 自己包 {settings: …}，这里只提交字段。
          const r = await window.API.saveSettings({ update_proxy: this.updateProxy });

          if (r && r.settings) this.settings = r.settings;

          // 后端会收敛地址，以它返回的为准

          this.updateProxy = String((this.settings && this.settings.update_proxy) || "");

          this.toast(this.t(this.updateProxy ? "update.proxySaved" : "update.proxyCleared"));

        } catch (e) {

          this.toast(String(e.message || e), "err");

        } finally {

          this.updateProxySaving = false;

        }

      },


      clearUpdateProxy: async function () {

        this.updateProxy = "";

        await this.saveUpdateProxy();

      },


      ic: function (name) { return ICONS[name] || ""; },

      t: function (key, vars) {
        if (!this._tc || this._tlang !== this.lang) {
          this._tc = I18N.makeT(this.lang);
          this._tlang = this.lang;
        }
        return this._tc(key, vars);
      },

      stLabel: function (state) {
        const info = FMT.stateInfo(state);
        const key = "state." + state;
        let label = this.t(key);
        if (label === key) label = info.label || state;
        return { label: label, tone: info.tone, group: info.group };
      },

      /* Log timestamps render as two stacked spans on mobile (date / time),
         one fixed-width column on desktop. Splitting here keeps the same
         template for both viewports and avoids reassembling `YYYY-MM-DD HH:MM`
         on the css side. */
      logDate: function (ts) {
        const full = FMT.fmtDate(ts);
        const sp = full.indexOf(" ");
        return sp > 0 ? full.slice(0, sp) : full;
      },
      logTime: function (ts) {
        const full = FMT.fmtDate(ts);
        const sp = full.indexOf(" ");
        return sp > 0 ? full.slice(sp + 1) : "";
      },

      /* Current-label getters for the mobile picker triggers. The settings-
         page labels here are already translated via t(); numeric enums
         (refresh interval, sort key) keep their pre-baked strings. */
      themeLabel: function () { return this.t("settings.theme." + this.settings.theme_mode); },
      intervalLabel: function () {
        const k = { 1000: "1 s", 2000: "2 s", 3000: "3 s", 5000: "5 s", 10000: "10 s" };
        return k[this.settings.refresh_ms] || (this.settings.refresh_ms / 1000) + " s";
      },
      sortLabel: function () { return this.t("torrents.sort." + this.sortKey); },
      serverKindLabel: function () {
        return this.serverForm && this.serverForm.kind === "transmission" ? "Transmission" : "qBittorrent";
      },
      filePrioLabel: function (p) {
        const k = { 0: "skip", 1: "normal", 6: "high", 7: "max" };
        const key = "detail.prio." + (k[String(p)] || "normal");
        return this.t(key);
      },
serverName: function () {
  const s = this.servers.find((x) => x.id === this.currentId);
  return s ? s.name : "";
},

      /* qBittorrent hands back connection_status as a raw English token
         (connected / firewalled / ...) - translate it, and pass anything we
         don't have a key for straight through instead of showing a missing key. */
      connLabel: function (v) {
        if (!v) return "—";
        const key = "conn." + String(v).toLowerCase();
        const out = this.t(key);
        return out === key ? String(v) : out;
      },

      /* 停留时长按「读得完」算，不按「成功/失败」算。
         200ms/字 = 300 字/分的保守阅读速度；base 保证短句也有基本可读时间；
         封顶 9 秒 —— 再长就不该靠一闪而过的提示，要留在页面上。
         原先 err 6s / 其余 3s 与文案长度无关，61 字的和 3 字的给了一样久。 */
      toastDwell: function (text, kind) {
        const n = String(text || "").length;
        const base = kind === "err" ? 3200 : 2600;
        return Math.min(9000, Math.max(base, n * 200));
      },

      toast: function (text, kind) {
        const id = Date.now() + Math.random();
        this.toasts.push({ id: id, text: text, kind: kind || "" });
        const self = this;
        const ms = this.toastDwell(text, kind);
        setTimeout(function () {
          self.toasts = self.toasts.filter(function (t) { return t.id !== id; });
        }, ms);
      },

      /* Mobile action-sheet picker. Call from a v-if="!isMobile" select's
         sister button. cfg = { title, options:[{value,label}], value, onPick }.
         Picking a value calls onPick(picked), passing the same shape (value or
         string) the underlying @change would have received. */
      openPicker: function (cfg) {
        this.pickerState = cfg;
      },
      closePicker: function (val) {
        const p = this.pickerState;
        this.pickerState = null;
        if (val !== undefined && p && typeof p.onPick === "function") p.onPick(val);
      },

      /* ---------------- bootstrap ---------------- */
      init: async function () {
        try {
          const params = new URLSearchParams(location.search);
          const wanted = params.get("view");
          if (wanted && this.navItems.some((n) => n.id === wanted)) this.view = wanted;
          this.deepHash = params.get("hash") || "";

          const cfg = await API.config();
          this.appVersion = cfg.app_version || "1.0.0";
          this.settings = Object.assign(this.settings, cfg.settings || {});
          // 代理与 Token 输入框都跟着已保存的值走：换浏览器打开也能看到当前
          // 生效的地址、以及 Token 到底存没存上。只回填代理会让 Token 框永远
          // 是空的，用户以为没保存成功，只能反复重填。
          this.updateProxy = String((cfg.settings && cfg.settings.update_proxy) || "");
          this.updateToken = String((cfg.settings && cfg.settings.update_token) || "");
          if (!this.settings.theme_mode) this.settings.theme_mode = this.settings.theme || "dark";

          const wantedTheme = params.get("theme");
          if (wantedTheme === "light" || wantedTheme === "dark" || wantedTheme === "system") {
            this.themeOverride = wantedTheme;
          }
          const wantedLang = params.get("lang");
          /* ?lang= must be able to force either language - testing the "en"
             branch alone left ?lang=zh silently falling back to the saved
             setting, so the deep link could never switch back to Chinese. */
          if (wantedLang === "en" || wantedLang === "zh") this.lang = wantedLang;
          else this.lang = this.settings.lang === "en" ? "en" : "zh";
          this.settings.lang = this.lang;
          this._tc = I18N.makeT(this.lang);
          this._tlang = this.lang;
          document.documentElement.setAttribute("lang", this.lang === "zh" ? "zh-CN" : "en");
          this.collapsed = !!this.settings.collapsed;

          this.servers = cfg.servers || [];
          this.currentId = cfg.current || (this.servers[0] && this.servers[0].id) || "";
          this.applyTheme();
          this.loaded = true;
          this.loadBackupStatus();
          if (this.view === "servers") this.testAllServers();
          if (this.currentId) await this.bootstrapServer();
          this.tick();
          setInterval(this.tick, 1000);
          /* deferred: the panel must paint before we spend a network round
             trip on the release feed (which may be slow or unreachable) */
          setTimeout(() => { this.checkUpdate(false); }, 1500);
        } catch (e) {
          this.loaded = true;
          this.toast(this.t("err.loadConfig", { v: e.message }), "err");
        }
      },

      bootstrapServer: async function () {
        try {
          /* app/version 返回纯文本版本号（如 v5.0.2），同样会被通用守卫误判，
             用 rawResponse 取原始文本。 */
          const res = await API.qb("api/v2/app/version", { rawResponse: true });
          const v = (res.text || "").trim();
          this.qbVersion = res.status === 200 ? v.replace(/^"|"$/g, "") : "";
        } catch (e) { /* ignore */ }
        this.loadPrefs();
        await this.refresh(true);
      },

      /* ---------------- theme / language / sidebar ---------------- */
      applyTheme: function () {
        const mode = this.themeMode;
        let eff = mode;
        if (mode === "system") {
          eff = (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) ? "dark" : "light";
        }
        this.theme = eff;
        document.documentElement.setAttribute("data-theme", eff);
        this.$nextTick(this.drawCharts);
      },

      cycleTheme: function () {
        const cur = this.themeMode;
        const next = THEME_ORDER[(THEME_ORDER.indexOf(cur) + 1) % THEME_ORDER.length];
        this.themeOverride = "";
        this.settings.theme_mode = next;
        this.applyTheme();
        this.saveSettings();
        this.toast(this.t(next === "dark" ? "msg.themeDark" : next === "light" ? "msg.themeLight" : "msg.themeSystem"));
      },

      setThemeMode: function (mode) {
        this.settings.theme_mode = mode;
        this.applyTheme();
        this.saveSettings();
      },

      toggleLang: function () {
        this.setLang(this.lang === "zh" ? "en" : "zh");
      },

      setLang: function (lang) {
        this.lang = lang === "en" ? "en" : "zh";
        this.settings.lang = this.lang;
        this._tc = I18N.makeT(this.lang);
        this._tlang = this.lang;
        document.documentElement.setAttribute("lang", this.lang === "zh" ? "zh-CN" : "en");
        this.saveSettings();
        this.toast(this.t("msg.langSwitched"));
      },

      toggleCollapse: function () {
        this.collapsed = !this.collapsed;
        this.settings.collapsed = this.collapsed;
        this.saveSettings();
        this.$nextTick(this.drawCharts);
      },

      /* ---------------- polling ---------------- */
      tick: function () {
        const now = Date.now();
        const iv = Number(this.settings.refresh_ms) || 2000;
        if (!this._lastPoll || now - this._lastPoll >= iv) {
          this._lastPoll = now;
          this.refresh();
        }
        if (this.logAuto && this.view === "logs" && (!this._lastLog || now - this._lastLog >= 5000)) {
          this._lastLog = now;
          this.loadLogs();
        }
      },

      refresh: async function (force) {
        if (!this.currentId || this.busy) return;
        if (force) this.busy = true;
        /* 顶栏那个按钮的旋转反馈。
           后端在局域网里往往几十毫秒就回来了，动画还没转完就停 —— 点下去像
           什么都没发生。所以这里保证「至少转 SPIN_MIN 毫秒」：请求和计时并行
           跑，谁慢等谁。这不影响数据本身，只是让操作可见。 */
        const SPIN_MIN = 600;
        if (force) this.refreshSpin = true;
        const spinStart = Date.now();
        try {
          const d = await API.qb("api/v2/sync/maindata");
          this.connected = true;
          this.connError = "";
          if (d && d.server_state) this.stats = Object.assign({}, this.stats, d.server_state);
          if (d && d.torrents) {
            let list;
            if (d.full_update) {
              list = Object.keys(d.torrents).map(function (h) {
                return Object.assign({ hash: h }, d.torrents[h]);
              });
            } else {
              const map = {};
              this.torrents.forEach(function (t) { map[t.hash] = t; });
              Object.keys(d.torrents).forEach(function (h) {
                map[h] = Object.assign({}, map[h] || {}, d.torrents[h], { hash: h });
              });
              (d.removed || []).forEach(function (h) { delete map[h]; });
              list = Object.keys(map).map(function (h) { return map[h]; });
            }
            this.torrents = list;
            const alive = {};
            list.forEach(function (t) { alive[t.hash] = true; });
            this.selection = this.selection.filter(function (h) { return alive[h]; });
            this.maybeDeepLink();
          }
          if (this.detail) this.syncDetail();
        } catch (e) {
          this.connected = false;
          this.connError = e.message;
        } finally {
          if (force) {
            const waited = Date.now() - spinStart;
            if (waited < SPIN_MIN) {
              await new Promise((r) => setTimeout(r, SPIN_MIN - waited));
            }
            this.refreshSpin = false;
            this.busy = false;
          }
        }
      },

      maybeDeepLink: function () {
        if (!this.deepHash || this._deepDone) return;
        const want = this.deepHash;
        const t = this.torrents.filter(function (x) { return x.hash === want; })[0];
        if (t) {
          this._deepDone = true;
          this.openDetail(t.hash);
        }
      },

      syncDetail: function () {
        const h = this.detail.hash;
        const fresh = this.torrents.filter(function (t) { return t.hash === h; })[0];
        if (!fresh) this.closeDetail();
        else this.detail = fresh;
      },

      go: function (id) {
        this.view = id;
        this.navOpen = false;
        if (id === "logs") this.loadLogs();
        if (id === "settings") {
          this.loadBackupStatus();
          this.loadNotify();
        }
        if (id === "servers") this.testAllServers();
        if (id === "stats" || id === "dash") this.$nextTick(this.drawCharts);
      },

      /* entering the servers page probes every server once, so the status
         chips are meaningful without having to click 测试连接 by hand */
      testAllServers: async function () {
        const list = this.servers.slice();
        for (let i = 0; i < list.length; i++) {
          const sid = list[i].id;
          this.serverState = Object.assign({}, this.serverState, { [sid]: "testing" });
          try {
            const r = await API.testServer(sid, {});
            this.serverState = Object.assign({}, this.serverState, { [sid]: !!(r && r.ok) });
          } catch (e) {
            this.serverState = Object.assign({}, this.serverState, { [sid]: false });
          }
        }
      },

      /* ---------------- torrent actions ---------------- */
      hashes: function (list) {
        return (list || []).map(function (t) { return t.hash; }).join("|");
      },

      torrentAction: async function (action, t) {
        const map = {
          pause: "api/v2/torrents/pause",
          resume: "api/v2/torrents/resume",
          recheck: "api/v2/torrents/recheck",
          reannounce: "api/v2/torrents/reannounce",
          increasePrio: "api/v2/torrents/increasePrio",
          decreasePrio: "api/v2/torrents/decreasePrio",
        };
        if (!map[action]) return;
        try {
          await API.qb(map[action], { method: "POST", form: true, body: { hashes: t.hash } });
          await this.refresh();
        } catch (e) {
          this.toast(this.t("err.torrentActionFailed", { v: e.message }), "err");
        }
      },

      togglePause: function (t) {
        this.torrentAction(FMT.isPaused(t) ? "resume" : "pause", t);
      },

      bulk: async function (action) {
        const hashes = this.hashes(this.selectedTorrents);
        if (!hashes) return;
        const path = action === "pause" ? "api/v2/torrents/pause"
          : action === "resume" ? "api/v2/torrents/resume"
          : "api/v2/torrents/recheck";
        try {
          await API.qb(path, { method: "POST", form: true, body: { hashes: hashes } });
          this.toast(this.t("msg.submitted", { n: this.selection.length }));
          await this.refresh();
        } catch (e) {
          this.toast(this.t("err.bulkFailed", { v: e.message }), "err");
        }
      },

      askDelete: function (list) {
        if (!list || !list.length) return;
        if (!this.settings.confirm_delete) {
          this.doDelete(list, false);
          return;
        }
        const self = this;
        this.confirmBox = {
          title: this.t("confirm.title"),
          text: list.length > 1
            ? this.t("confirm.many", { n: list.length })
            : this.t("confirm.one", { name: list[0].name }),
          askFiles: true,
          deleteFiles: false,
          okText: this.t("confirm.ok"),
          onOk: function (box) {
            self.confirmBox = null;
            self.doDelete(list, box.deleteFiles);
          },
        };
      },

      doDelete: async function (list, deleteFiles) {
        try {
          await API.qb("api/v2/torrents/delete", {
            method: "POST",
            form: true,
            body: { hashes: this.hashes(list), deleteFiles: deleteFiles ? "true" : "false" },
          });
          this.toast(this.t("msg.deleted", { n: list.length }));
          this.selection = [];
          if (this.detail && list.some((t) => t.hash === this.detail.hash)) this.closeDetail();
          await this.refresh();
        } catch (e) {
          this.toast(this.t("err.deleteFailed", { v: e.message }), "err");
        }
      },

      toggleAll: function (checked) {
        this.selection = checked ? this.visibleTorrents.map(function (t) { return t.hash; }) : [];
      },

      openLimit: function () {
        this.limitForm = { dl: 0, up: 0 };
        this.limitOpen = true;
      },

      applyLimit: async function () {
        const hashes = this.hashes(this.selectedTorrents);
        if (!hashes) return;
        try {
          await API.qb("api/v2/torrents/setDownloadLimit", {
            method: "POST", form: true,
            body: { hashes: hashes, limit: this.unitToBytes(this.limitForm.dl, this.limitFormUnit.dl) },
          });
          await API.qb("api/v2/torrents/setUploadLimit", {
            method: "POST", form: true,
            body: { hashes: hashes, limit: this.unitToBytes(this.limitForm.up, this.limitFormUnit.up) },
          });
          this.limitOpen = false;
          this.toast(this.t("msg.limitApplied"));
          await this.refresh();
        } catch (e) {
          this.toast(this.t("err.applyFailed", { v: e.message }), "err");
        }
      },

      /* ---------------- add ---------------- */
      openAdd: function () {
        this.addTab = "link";
        this.addForm = { urls: "", savepath: "", category: "", tags: "", paused: false, file: null };
        this.addOpen = true;
      },

      onPickFile: function (ev) {
        const f = ev.target.files && ev.target.files[0];
        this.addForm.file = f || null;
      },

      submitAdd: async function () {
        const f = this.addForm;
        if (this.addTab === "file" && !f.file) { this.toast(this.t("err.pickFile"), "err"); return; }
        if (this.addTab === "link" && !f.urls.trim()) { this.toast(this.t("err.enterUrl"), "err"); return; }
        this.busy = true;
        try {
          if (this.addTab === "file") {
            const res = await API.uploadTorrent(f.file, {
              filename: f.file.name, savepath: f.savepath, category: f.category,
              tags: f.tags, paused: f.paused ? "true" : "false",
            });
            if (!res || res.ok === false) throw new Error((res && res.body) || "failed");
          } else {
            /* qBittorrent 的 torrents/add 成功时返回纯文本 "Ok."（失败 "Fails."），
               不是 JSON。通用 request() 的「200 非 JSON 即报错」守卫会把成功的
               "Ok." 当成坏响应抛错，导致任务明明加上了却提示「添加失败」。
               这里用 rawResponse 拿原始文本自行判定。 */
            const res = await API.qb("api/v2/torrents/add", {
              method: "POST",
              form: true,
              rawResponse: true,
              body: {
                urls: f.urls.trim().split(/\s*\n\s*/).filter(Boolean).join("\n"),
                savepath: f.savepath, category: f.category, tags: f.tags,
                paused: f.paused ? "true" : "false",
              },
            });
            if (res.status !== 200) throw new Error("HTTP " + res.status);
            const rtext = (res.text || "").trim();
            if (/^fails\.?$/i.test(rtext)) throw new Error(this.t("err.addRejected"));
            /* "Ok." 或空响应体都表示下载器已接受任务 */
          }
          this.addOpen = false;
          this.toast(this.t("msg.added"));
          await this.refresh();
        } catch (e) {
          this.toast(this.t("err.addFailed", { v: e.message }), "err");
        } finally {
          this.busy = false;
        }
      },

      /* ---------------- detail ---------------- */
      openDetail: function (hash) {
        const t = this.torrents.filter(function (x) { return x.hash === hash; })[0];
        if (!t) return;
        this.detail = t;
        this.detailTab = "general";
        this.props = null;
        this.files = [];
        this.trackers = [];
        this.peers = [];
        this.loadProps();
      },

      closeDetail: function () {
        this.detail = null;
        this.props = null;
      },

      onDetailTab: function (tab) {
        if (tab === "general") this.loadProps();
        if (tab === "files" && !this.files.length) this.loadFiles();
        if (tab === "trackers" && !this.trackers.length) this.loadTrackers();
        if (tab === "peers" && !this.peers.length) this.loadPeers();
      },

      loadProps: async function () {
        if (!this.detail) return;
        this.propsLoading = true;
        try {
          const arr = await API.qb("api/v2/torrents/properties", { params: { hash: this.detail.hash } });
          this.props = Array.isArray(arr) ? arr[0] : arr;
        } catch (e) { this.props = null; } finally { this.propsLoading = false; }
      },

      loadFiles: async function () {
        if (!this.detail) return;
        this.filesLoading = true;
        try {
          const arr = await API.qb("api/v2/torrents/files", { params: { hash: this.detail.hash } });
          this.files = Array.isArray(arr) ? arr : [];
        } catch (e) { this.files = []; } finally { this.filesLoading = false; }
      },

      loadTrackers: async function () {
        if (!this.detail) return;
        this.trackersLoading = true;
        try {
          const arr = await API.qb("api/v2/torrents/trackers", { params: { hash: this.detail.hash } });
          this.trackers = (Array.isArray(arr) ? arr : []).filter(function (t) {
            return t.url && t.url.indexOf("*") !== 0;
          });
        } catch (e) { this.trackers = []; } finally { this.trackersLoading = false; }
      },

      loadPeers: async function () {
        if (!this.detail) return;
        this.peersLoading = true;
        try {
          const d = await API.qb("api/v2/sync/torrentPeers", { params: { hash: this.detail.hash } });
          const raw = (d && d.peers) || {};
          const self = this;
          const out = [];
          Object.keys(raw).forEach(function (k) {
            const p = raw[k];
            const idx = k.lastIndexOf(":");
            out.push({
              ip: idx > 0 ? k.slice(0, idx) : k,
              port: idx > 0 ? k.slice(idx + 1) : "",
              client: p.client || "",
              origin: p.origin === 1 ? self.t("detail.inbound") : self.t("detail.outbound"),
              progress: p.progress,
              dl_speed: p.dl_speed,
              up_speed: p.up_speed,
            });
          });
          out.sort(function (a, b) { return (b.dl_speed + b.up_speed) - (a.dl_speed + a.up_speed); });
          this.peers = out;
        } catch (e) { this.peers = []; } finally { this.peersLoading = false; }
      },

      setFilePrio: async function (idx, priority) {
        try {
          await API.qb("api/v2/torrents/filePrio", {
            method: "POST", form: true,
            body: { hash: this.detail.hash, id: idx, priority: priority },
          });
          this.toast(this.t("msg.prioUpdated"));
          this.loadFiles();
        } catch (e) {
          this.toast(this.t("err.filePrioFailed", { v: e.message }), "err");
        }
      },

      trackerStatus: function (code) { return TRACKER_STATUS[code] || "—"; },

      progressClass: function (t) {
        if (FMT.isError(t)) return "err";
        if (FMT.isDone(t)) return t.upspeed ? "done" : "paused";
        if (FMT.isPaused(t)) return "paused";
        return "";
      },

      setSort: function (key) {
        if (this.sortKey === key) this.sortAsc = !this.sortAsc;
        else { this.sortKey = key; this.sortAsc = key === "name"; }
      },

      /* ---------------- servers ---------------- */
      openServerForm: function (s) {
        this.serverTestMsg = "";
        this.serverForm = s ? Object.assign({}, s, { password: "" }) : {
          id: "", name: "", kind: "qbittorrent", url: "", username: "", password: "", verify_ssl: false,
        };
      },

      saveServer: async function () {
        const f = this.serverForm;
        if (!f.url.trim()) { this.toast(this.t("err.needUrl"), "err"); return; }
        const known = this.servers.map(function (s) { return s.id; });
        this.busy = true;
        try {
          if (f.id) await API.updateServer(f.id, f);
          else await API.addServer(f);
          const cfg = await API.config();
          this.servers = cfg.servers || [];
          if (!this.currentId) this.currentId = cfg.current || (this.servers[0] && this.servers[0].id);
          /* the entry just written: the edited id, or whatever id is new */
          const saved = f.id
            ? this.servers.filter((s) => s.id === f.id)[0]
            : this.servers.filter((s) => known.indexOf(s.id) < 0)[0];
          this.serverForm = null;
          this.toast(this.t("server.saved"));
          if (this.currentId) await this.bootstrapServer();
          /* probe it right away so the status chip is meaningful without the
             user having to hit 测试连接 by hand after every save */
          if (saved) await this.testServer(saved);
        } catch (e) {
          if (e.status === 409) this.toast(this.t("err.duplicateServer"), "err");
          else this.toast(this.t("err.saveFailed", { v: e.message }), "err");
        } finally { this.busy = false; }
      },

      testFormServer: async function () {
        const f = this.serverForm;
        this.serverTestMsg = this.t("server.testing");
        try {
          const r = await API.testServer(f.id || "_new", f);
          const ok = r && r.ok;
          this.serverTestMsg = ok
            ? (this.t("msg.testFormOk") + (r.result && r.result.version ? " · " + r.result.version : ""))
            : this.t("msg.testFailForm", { v: (r.result && r.result.error) || "?" });
          if (ok && f.id) this.serverState = Object.assign({}, this.serverState, { [f.id]: true });
        } catch (e) {
          this.serverTestMsg = this.t("msg.testFailForm", { v: e.message });
        }
      },

      testServer: async function (s) {
        this.toast(this.t("msg.testing", { name: s.name }));
        try {
          const r = await API.testServer(s.id, {});
          const ok = r && r.ok;
          this.serverState = Object.assign({}, this.serverState, { [s.id]: ok });
          this.toast(ok
            ? (this.t("msg.testOk", { name: s.name }) + (r.result && r.result.version ? " · " + r.result.version : ""))
            : this.t("err.testFail", { name: s.name, v: (r.result && r.result.error) || "?" }),
            ok ? "" : "err");
        } catch (e) {
          this.serverState = Object.assign({}, this.serverState, { [s.id]: false });
          this.toast(this.t("err.testFailed", { v: e.message }), "err");
        }
      },

      switchServer: async function (id) {
        if (!id || id === this.currentId) return;
        try {
          await API.setCurrent(id);
          this.currentId = id;
          this.torrents = [];
          this.stats = {};
          this.selection = [];
          this.closeDetail();
          await this.bootstrapServer();
          this.toast(this.t("msg.switched"));
        } catch (e) {
          this.toast(this.t("err.switchFailed", { v: e.message }), "err");
        }
      },

      askDeleteServer: function (s) {
        const self = this;
        this.confirmBox = {
          title: this.t("server.removeTitle"),
          text: this.t("server.removeText", { name: s.name }),
          okText: this.t("server.delete"),
          onOk: async function () {
            self.confirmBox = null;
            try {
              await API.deleteServer(s.id);
              const cfg = await API.config();
              self.servers = cfg.servers || [];
              if (self.currentId === s.id) {
                self.currentId = cfg.current || (self.servers[0] && self.servers[0].id) || "";
                self.torrents = [];
                if (self.currentId) await self.bootstrapServer();
              }
              self.toast(self.t("server.deleted"));
            } catch (e) {
              self.toast(self.t("err.deleteFailed", { v: e.message }), "err");
            }
          },
        };
      },

      /* ---------------- settings ---------------- */
      loadPrefs: async function () {
        try {
          const p = await API.qb("api/v2/app/preferences");
          this.prefs = p && typeof p === "object" ? p : {};
          // the stored limit is bytes/s - show it in whichever unit is selected
          this.limitValue.dl = this.bytesToUnit(this.prefs.dl_limit, this.limitUnit.dl);
          this.limitValue.up = this.bytesToUnit(this.prefs.up_limit, this.limitUnit.up);
        } catch (e) { /* ignore */ }
      },

      bytesToUnit: function (bytes, unit) {
        const v = (Number(bytes) || 0) / (LIMIT_UNITS[unit] || 1024);
        return Number(v.toFixed(v < 10 ? 2 : 0));
      },

      unitToBytes: function (value, unit) {
        return Math.round((Number(value) || 0) * (LIMIT_UNITS[unit] || 1024));
      },

      /* Switching the unit deliberately keeps the number the user typed and
         re-interprets it ("100" then pick MB/s = 100 MB/s). Changing it the
         other way round would turn a plain 100 into 0.0977 and back again. */
      setLimitUnit: function (which, unit) {
        if (!LIMIT_UNITS[unit]) return;
        this.limitUnit[which] = unit;
      },

      applyPref: async function (key) {
        const body = {};
        body[key] = this.prefs[key];
        await this._applyPrefBody(body);
      },

      applyGlobalLimit: async function (which) {
        const key = which === "dl" ? "dl_limit" : "up_limit";
        const typed = which === "dl" ? this.limitValue.dl : this.limitValue.up;
        const bytes = this.unitToBytes(typed, this.limitUnit[which]);
        const body = {};
        body[key] = bytes;
        const ok = await this._applyPrefBody(body);
        // keep the "current:" hint honest without waiting for a full pref reload
        if (ok) this.prefs[key] = bytes;
      },

      _applyPrefBody: async function (body) {
        try {
          await API.qb("api/v2/app/setPreferences", {
            method: "POST", form: true, body: { json: JSON.stringify(body) },
          });
          this.toast(this.t("msg.applied"));
          await this.refresh();
          return true;
        } catch (e) {
          this.toast(this.t("err.applyFailed", { v: e.message }), "err");
          return false;
        }
      },

      saveSettings: async function () {
        try {
          await API.saveSettings(this.settings);
        } catch (e) {
          this.toast(this.t("err.saveFailed", { v: e.message }), "err");
        }
      },

      /* ---------------- logs ---------------- */
      resetLogs: function () {
        this.logs = [];
        this._lastLog = 0;
      },
      loadLogs: async function () {
        /* snapshot the server id: a switch can land while this request is in
           flight and the reply would then belong to the previous downloader */
        const sid = this.currentId;
        this.logsLoading = true;
        try {
          const params = {};
          ["normal", "info", "warning", "critical"].forEach((k) => { params[k] = false; });
          params[this.logLevel] = true;
          const arr = await API.qb("api/v2/log/main", { params: params });
          if (sid !== this.currentId) return;
          const order = { critical: "err", warning: "warn", info: "", normal: "" };
          this.logs = (Array.isArray(arr) ? arr : []).map(function (l) {
            return { timestamp: l.timestamp, message: l.message, type: order[l.type] || "" };
          }).reverse();
        } catch (e) {
          if (sid === this.currentId) this.logs = [];
        } finally {
          if (sid === this.currentId) this.logsLoading = false;
        }
      },

      /* ---------------- backups ---------------- */
      loadBackupStatus: async function () {
        try {
          const s = await API.backupStatus();
          this.autoStatus = s || {};
          this.autoForm = {
            enabled: !!s.enabled,
            interval: s.interval_hours || 24,
            retention: s.retention_days || 30,
          };
        } catch (e) { /* keep previous values */ }
      },

      exportToFolder: async function () {
        try {
          const r = await API.backupToFolder();
          this.toast(this.t("backup.folderWritten", { path: (r && r.path) || "?" }));
          await this.loadBackupStatus();
        } catch (e) {
          this.toast(this.t("backup.exportFailed", { v: e.message }), "err");
        }
      },

      /* Click-through <a href download> is unreliable inside the fnOS phone
         WebView: blob: URLs never reach the WebView's DownloadListener, so
         the fetch+blob dance saves nothing there and the user only sees the
         success toast. Desktop browsers handle blob downloads natively and
         get the richer flow (real error toasts, no page navigation); phones
         navigate straight to the attachment URL instead, which any
         DownloadListener / system download manager can catch. */
      exportBackup: async function () {
        if (this.isMobile) {
          window.location.href = API.exportUrl;
          this.toast(this.t("backup.downloadStarted"));
          return;
        }
        try {
          const resp = await fetch(API.exportUrl, { credentials: "same-origin", cache: "no-store" });
          if (!resp.ok) throw new Error("HTTP " + resp.status);
          const dispo = resp.headers.get("content-disposition") || "";
          const m = dispo.match(/filename="?([^"]+)"?/);
          const name = (m && m[1]) || "qbpanel-backup.json";
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url; a.download = name; a.style.display = "none";
          document.body.appendChild(a); a.click(); a.remove();
          setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
          this.toast(this.t("backup.exported"));
        } catch (e) {
          this.toast(this.t("backup.exportFailed", { v: e.message }), "err");
        }
      },

      onPickBackup: function (ev) {
        const f = ev.target.files && ev.target.files[0];
        this.backupFile = f || null;
      },

      doImport: async function () {
        if (!this.backupFile) return;
        this.busy = true;
        try {
          await API.backupImport(this.backupFile);
          this.toast(this.t("backup.importOk"));
          setTimeout(function () { location.reload(); }, 900);
        } catch (e) {
          this.toast(e.status === 400 ? this.t("backup.invalid")
            : this.t("backup.importFailed", { v: e.message }), "err");
        } finally {
          this.busy = false;
        }
      },

      /* Phone-sized label for a backup: drop the constant prefix so the
         date+time (the only part that differs) fits without ellipsis. */
      backupLabel: function (name) {
        const s = String(name || "");
        const m = s.match(/(\d{8}-\d{6}.*)$/);
        return m ? m[1] : s;
      },

      saveAuto: async function () {
        const st = this.autoStatus || {};
        const iv = Number(this.autoForm.interval) || 0;
        const rt = Number(this.autoForm.retention) || 0;
        if (iv < (st.interval_min || 1) || iv > (st.interval_max || 8760) ||
            rt < (st.retention_min || 1) || rt > (st.retention_max || 3650)) {
          this.toast(this.t("auto.rangeError"), "err");
          return;
        }
        this.settings.auto_backup_enabled = !!this.autoForm.enabled;
        this.settings.auto_backup_interval_hours = iv;
        this.settings.auto_backup_retention_days = rt;
        try {
          await API.saveSettings(this.settings);
          this.toast(this.t("auto.saved"));
          await this.loadBackupStatus();
        } catch (e) {
          this.toast(this.t("err.saveFailed", { v: e.message }), "err");
        }
      },

      runBackupNow: async function () {
        try {
          const r = await API.backupRun();
          const name = r && r.path ? String(r.path).split(/[\\/]/).pop() : "";
          this.toast(this.t("auto.ran", { name: name }));
          await this.loadBackupStatus();
        } catch (e) {
          this.toast(this.t("backup.exportFailed", { v: e.message }), "err");
        }
      },

      askRestore: function (b) {
        const self = this;
        this.confirmBox = {
          title: this.t("backup.restore"),
          text: this.t("backup.confirmRestore", { name: b.name }),
          okText: this.t("backup.restore"),
          onOk: async function () {
            self.confirmBox = null;
            try {
              await API.backupRestore(b.name);
              self.toast(self.t("backup.restoreOk"));
              setTimeout(function () { location.reload(); }, 900);
            } catch (e) {
              self.toast(self.t("backup.importFailed", { v: e.message }), "err");
            }
          },
        };
      },

      askDeleteBackup: function (b) {
        const self = this;
        this.confirmBox = {
          title: this.t("backup.delete"),
          text: b.name,
          okText: this.t("backup.delete"),
          onOk: async function () {
            self.confirmBox = null;
            try {
              await API.backupDelete(b.name);
              self.toast(self.t("backup.deleted"));
              await self.loadBackupStatus();
            } catch (e) {
              self.toast(self.t("err.deleteFailed", { v: e.message }), "err");
            }
          },
        };
      },

      /* ---------------- storage / cleanup ---------------- */
      loadStorage: async function () {
        this.storageLoading = true;
        try {
          const d = await API.maintenanceStorage();
          this.storageData = d || { items: [], total: 0, updates: [] };
        } catch (e) {
          if (!this.storageData || !this.storageData.items) {
            this.storageData = { items: [], total: 0, updates: [] };
          }
        } finally {
          this.storageLoading = false;
        }
      },
      /* 清理前先确认，再调接口，最后刷新统计。 */
      askCleanup: function (target) {
        const self = this;
        const titles = {
          updates: "settings.storage.cleanUpdates",
          logs: "settings.storage.cleanLogs",
          all: "settings.storage.cleanAll",
        };
        const texts = {
          updates: "settings.storage.cleanUpdatesText",
          logs: "settings.storage.cleanLogsText",
          all: "settings.storage.cleanAllText",
        };
        const freed = this.storageTotalFor(target);
        this.confirmBox = {
          title: this.t(titles[target] || titles.all),
          text: this.t(texts[target] || texts.all, { v: this.fmt.fmtBytes(freed) }),
          okText: this.t("settings.storage.cleanOk"),
          onOk: async function () {
            self.confirmBox = null;
            await self.runCleanup(target);
          },
        };
      },
      /* 当前运行版本的安装包受后端保护，不计入可回收空间。 */
      storageTotalFor: function (target) {
        const items = (this.storageData && this.storageData.items) || [];
        const pick = (keys) => items
          .filter(function (it) { return keys.indexOf(it.key) >= 0; })
          .reduce(function (sum, it) { return sum + (Number(it.bytes) || 0); }, 0);
        let updates = pick(["updates"]);
        const cur = (this.storageData && this.storageData.current_version) || "";
        if (cur) {
          ((this.storageData && this.storageData.updates) || []).forEach(function (u) {
            if (u && !u.partial && String(u.name || "").indexOf(cur) >= 0) {
              updates = Math.max(0, updates - (Number(u.bytes) || 0));
            }
          });
        }
        const logs = pick(["panel_log", "panel_log1", "update_log"]);
        if (target === "updates") return updates;
        if (target === "logs") return logs;
        return updates + logs;
      },
      runCleanup: async function (target) {
        if (this.storageBusy) return;
        this.storageBusy = target;
        try {
          const payload = { target: target };
          if (target === "updates" || target === "all") {
            payload.keep = Number(this.storageData.updates_keep) || 2;
          }
          if (target === "logs" || target === "all") payload.which = "all";
          const r = await API.maintenanceCleanup(target, payload);
          const freed = (r && Number(r.freed)) || 0;
          this.toast(this.t("settings.storage.cleaned", { v: this.fmt.fmtBytes(freed) }));
          if (r && r.warnings && r.warnings.length) {
            this.toast(String(r.warnings[0]), "err");
          }
          await this.loadStorage();
        } catch (e) {
          this.toast(this.t("settings.storage.cleanFailed", { v: e.message }), "err");
        } finally {
          this.storageBusy = "";
        }
      },

      /* ---------------- release check ----------------
         Fired once shortly after start-up (so the sidebar marker is already
         meaningful when the user opens the panel) and re-run on demand from
         the Update section. A failed check is not fatal: the panel keeps
         working and the section shows why it could not reach the feed. */
      updateReleaseUrl: function () {
        return (this.updateInfo && this.updateInfo.html_url) || "";
      },
      updateRepoLabel: function () {
        return (this.updateInfo && this.updateInfo.repo) || "Smi13zZ/qbpanel";
      },
      checkUpdate: async function (force) {
        if (this.updateChecking) return;
        this.updateChecking = true;
        this.updateError = "";
        /* 记下发起时刻，切回标签页时用它判断距上次检查够不够久 */
        this.lastUpdateCheckAt = Date.now();
        try {
          const r = await API.updateCheck(!!force);
          this.updateInfo = r || null;
          if (r && r.ok === false) {
            /* 原因优先走 code：服务端的 describe_error() 只翻译网络异常，其余
               文本是中文，直接回显会让英文界面冒出中文句子。 */
            const reason = r.error_code
              ? this.t("update.code." + r.error_code)
              : (r.error || "?");
            this.updateError = this.t("update.failed", { v: reason });
          } else if (r && r.has_update && !this._updateNotified) {
            this._updateNotified = true;
            this.toast(this.t("update.newToast", { v: r.latest }));
          }
        } catch (e) {
          this.updateError = this.t("update.failed", { v: e.message });
        } finally {
          this.updateChecking = false;
        }
      },

      /* ---------------- one-click update ---------------- */
      openUpdateSection: function () {
        this.settingsTab = "update";
        this.go("settings");
      },
      dismissUpdateBanner: function () {
        this.updateBanner = false;
      },
      dismissUpdateFail: function () {
        this.updateFailText = "";
      },
      installUpdate: function () {
        if (this.updateInstalling) return;
        if (!this.updateInfo || !this.updateInfo.has_update) {
          this.toast(this.t("update.upTitle"));
          return;
        }
        const self = this;
        this.confirmBox = {
          title: this.t("update.oneClick"),
          text: this.t("update.confirm", { v: this.updateInfo.latest }),
          okText: this.t("update.oneClick"),
          onOk: async function () {
            self.confirmBox = null;
            await self.runInstall();
          },
        };
      },
      /* 一键更新：面板在后台下载 + 校验 + 生成升级脚本，这里轮询进度。
         弹窗一直留着，直到面板被新版本替换、页面自动重连成功为止。 */
      runInstall: async function () {
        if (this.updateInstalling) return;
        this.updateInstalling = true;
        this.updateError = "";
        this.updateFailText = "";
        this.updateProgressDone = 0;
        this.updateProgressTotal = 0;
        this.updateInstallDetail = this.t("update.checking");
        this.updateInstallLog = "";
        this.updateInstallVersion = (this.updateInfo && this.updateInfo.latest) || "";
        this._updateFromVersion = this.appVersion;
        /* 一开机就轮询，第一次读到的还可能是安装前的 idle；只有真的看到过
           下载/安装过程，后面的 idle 才能当成「装完又退回来了」。 */
        this._updateSawActive = false;
        /* 上一次尝试的失败状态还在服务端存着（UPDATE_STATE 不会自己回 idle），
           而这一轮的安装请求要先把版本检查跑完才改阶段。不记住旧编号的话，第一个
           轮询就会读到上一轮的死信，弹窗当场关掉、报的还是上次的原因。
           这里先单独读一次编号当基线：页面刚打开时内存里还没有任何编号，靠安装
           请求的返回值又太晚（它要等整个下载结束）。 */
        this._updateIgnoreAttempt = this.updateAttempt || 0;
        try {
          const base = await API.updateStatus();
          if (base && typeof base.attempt === "number") {
            this._updateIgnoreAttempt = base.attempt;
            this.updateAttempt = base.attempt;
          }
        } catch (e) { /* 读不到就退回内存里的值 */ }
        /* 轮询必须先起来，再发安装请求：后端是在这个请求里同步下载安装包的，
           await 会一直挂到下载结束，等它返回才转向询的话，下载阶段一个进度都
           看不到。 */
        this.pollUpdateProgress(this._updateFromVersion);
        try {
          const r = await API.installUpdate();
          if (r && r.ok === false) throw this._updateRefusal(r);
          if (typeof r.attempt === "number") this.updateAttempt = r.attempt;
          this.updateRollbackReady = !!r.rollback;
        } catch (e) {
          clearTimeout(this.updateTimer);
          this.updateInstalling = false;
          /* api.js 把非 2xx 的响应体挂在 err.payload 上，服务端的 code 在那里 */
          const body = (e && e.payload) || {};
          this.failInstall({
            code: (e && e.code) || body.code || "",
            arg: (e && e.arg) || body.latest || "",
            rollback: body.rollback,
            message: (e && e.message) || "",
          });
        }
      },
      /* 服务端拒绝时下发的是语言中立的 code，界面自己翻译；旧服务端只给中文
         文本，这时按原文显示。 */
      _updateRefusal: function (res) {
        const err = new Error((res && res.error) || "install failed");
        err.code = (res && res.code) || "";
        err.arg = (res && res.latest) || "";
        err.rollback = !!(res && res.rollback);
        return err;
      },
      /* 统一的失败收尾：把提示同时交给设置页与全局横幅，并记下安装脚本有没有
         回滚包可退（没有就别说「已回滚」）。 */
      failInstall: function (err) {
        const code = (err && err.code) || "";
        const text = code
          ? this.t("update.code." + code, { v: (err && err.arg) || "" })
          : (err && err.message) || "";
        this.updateError = this.t("update.installFailed", { v: text });
        this.updateFailText = this.updateError;
        this.updateInstallDetail = "";
        if (err && typeof err.rollback === "boolean") this.updateRollbackReady = err.rollback;
      },
      /* 服务端进度是瞬时快照，网速快时两次轮询之间能差几十个百分点。
         显示值只增不减，避免进度条回头跳。阶段决定文案：下载 → 安装包就绪
         重启服务 → 等待新版本上线。进入安装/重启后总量不再有意义，把 total
         清零让进度区切成「准备中」，不假装还有百分比。 */
      applyUpdateState: function (st) {
        if (!st) return;
        /* 三条收敛规则，缺一条界面就会被旧快照打回去（26.11.19 及以前的
           故障形态）：

           1. 阶段只允许前进。checking < downloading < verifying < installing，
              后退的快照整帧丢弃 —— 它描述的是更早时刻的进度。
           2. total 只增不减，但只在 downloading 分支内。校验/安装阶段没有
              可测总量，那里清零是**有意**的，不能算「减少」。
           3. 单调性只在同一 attempt 内成立。attempt 变了说明是新一轮，必须
              整体重置：上一轮停在 installing、total 是 10 MB，而这一轮从
              checking、3 MB 的包开始，不重置就永远动不了。 */
        const ORDER = { checking: 0, downloading: 1, verifying: 2, installing: 3 };
        const rawPhase = String(st.phase || "");
        const attempt = typeof st.attempt === "number" ? st.attempt : 0;
        if (attempt !== this.updateMonoAttempt) {
          this.updateMonoAttempt = attempt;
          this.updateProgressDone = 0;
          this.updateProgressTotal = 0;
          this._updateMonoPhase = "";
        }
        const prevRank = ORDER[this._updateMonoPhase];
        const nextRank = ORDER[rawPhase];
        if (prevRank !== undefined && nextRank !== undefined && nextRank < prevRank) {
          return;
        }
        if (nextRank !== undefined) this._updateMonoPhase = rawPhase;

        const prevPct = this.updateProgressPct;
        if (typeof st.done === "number") {
          this.updateProgressDone = Math.max(this.updateProgressDone || 0, st.done);
        }
        if (typeof st.total === "number") {
          this.updateProgressTotal = rawPhase === "downloading"
            ? Math.max(this.updateProgressTotal || 0, st.total)
            : 0;
        }
        /* 阶段文案一律由前端按当前语言拼：服务端 detail 只在失败时才有意义
           （翻译好的原因），成功路径上是空串，直接回显会让英文界面冒出中文。 */
        if (rawPhase === "checking") {
          this.updateInstallDetail = this.t("update.checking");
        } else if (rawPhase === "downloading") {
          this.updateInstallDetail = this.t("update.downloading");
        } else if (rawPhase === "verifying") {
          this.updateInstallDetail = this.t("update.verifying");
        } else if (rawPhase === "installing") {
          this.updateInstallDetail = this.t("update.restarting");
        } else if (st.detail) {
          this.updateInstallDetail = st.detail;
        }
        /* install.log 是追加写的，下载阶段里面留着的还是上一次的记录。这时候
           贴出来会让人以为刚刚发生了「回滚」，所以在安装脚本真正开跑之前一律
           不显示，只有 installing 及之后才把它挂到卡片上。 */
        if (typeof st.log === "string") {
          this.updateInstallLog = st.phase === "downloading" ? "" : st.log;
        }
        if (st.phase === "downloading" || st.phase === "installing") this._updateSawActive = true;
        /* 阶段文案由服务端 detail 覆盖时也要保证百分比不回退 */
        if (this.updateProgressPct < prevPct) {
          this.updateProgressDone = Math.round(prevPct / 100 * (this.updateProgressTotal || 0));
        }
      },
      pollUpdateProgress: function (fromVersion) {
        const self = this;
        let misses = 0;
        clearTimeout(this.updateTimer);
        const tick = async function () {
          /* 面板被卸载/重启期间接口会连续失败若干次，这是升级的正常过程，
             不能一失败就当出错 —— 只要它还会回来，就继续等。 */
          try {
            const st = await API.updateStatus();
            misses = 0;
            if (st && typeof st.attempt === "number") self.updateAttempt = st.attempt;
            if (st && typeof st.rollback === "boolean") self.updateRollbackReady = st.rollback;
            if (st && st.phase === "failed") {
              /* 服务端不会自己回到 idle，重试的头几百毫秒读到的还是上一次的
                 失败状态。编号没变就说明这条死信不属于本轮，等新一轮开始。 */
              if (typeof st.attempt === "number" && st.attempt <= self._updateIgnoreAttempt) {
                self.updateTimer = setTimeout(tick, 400);
                return;
              }
              /* 下载/校验阶段的失败：此时安装脚本还没跑过，install.log 里
                 留着的是上一次的记录，贴出来只会把人引到别的原因上，所以
                 这一条只报翻译后的原因本身。 */
              self.updateInstalling = false;
              self.failInstall({ code: st.code || "", message: st.detail || "" });
              return;
            }
            /* 新版本已上线：面板报告的版本号不再是安装前那个。
               用「与起始版本不同」判断，比精确匹配目标版本号更耐得住
               tag 带前缀或资产名与版本号不完全一致的情况。 */
            if (st && st.current && fromVersion && st.current !== fromVersion) {
              self.finishUpdate(st.current);
              return;
            }
            /* 升级中途面板被换掉、新版本却没起来时，脚本会装回旧包再启动。
               于是回到这里的是「同一个版本 + 全新的 idle 状态」，而内存里
               的 updateInstalling 还是 true —— 原先会一直轮询下去，弹窗永远
               不消失。看到安装过程已经结束（idle）且版本没变，就按失败处理，
               并把 install.log 里的回滚记录留给卡片。 */
            if (st && st.phase === "idle" && self._updateSawActive) {
              const tail = (st.log || "").trim();
              /* 只有脚本真的进了回滚分支才说「已回滚」；进程被别的原因重启、
                 或装机超时，日志里没有这一行，就该提示去应用中心确认。 */
              const rolled = /rolling back/.test(tail);
              self.updateInstalling = false;
              self.updateError = self.t("update.installFailed", {
                v: self.t(rolled ? "update.rolledBack" : "update.installTimeout"),
              });
              self.updateFailText = self.updateError;
              self.updateInstallLog = tail;
              self.updateInstallDetail = "";
              return;
            }
            self.applyUpdateState(st);
          } catch (e) {
            misses += 1;
            if (misses > 180) {
              self.updateInstalling = false;
              self.updateError = self.t("update.installFailed", { v: self.t("update.installTimeout") });
              self.updateFailText = self.updateError;
              return;
            }
          }
          /* 400ms 轮询：更新包不大，在千兆内网不到 1 秒就下完，
             间隔太长只能抓到一两个中间值，看起来像「直接跳到完成」。 */
          self.updateTimer = setTimeout(tick, 400);
        };
        this.updateTimer = setTimeout(tick, 400);
      },
      /* 新版本装好了：进度拉满、给个提示，然后整体重新加载页面。
         面板在升级过程中被卸载重装，前端内存状态（版本号、设置、路由）
         都还是旧的，只刷新数据不够 —— 重载一次让页面跑在新版本上。 */
      finishUpdate: function (version) {
        const self = this;
        /* 这里的两个计数器是字节数，不是百分比：原先塞 100/100 让界面显示成
           「100 B / 100 B」。下载结束后真实总量本来就在，保持不动；下载阶段没
           拿到总量的情况下把 total 归零，进度区退回「准备中」，不会编一个数。 */
        if (!this.updateProgressTotal) this.updateProgressTotal = 0;
        this.updateInstallDetail = this.t("update.done", { v: version || "" });
        setTimeout(function () {
          self.updateInstalling = false;
          self.reloadWhenBack(0);
        }, 1500);
      },
      /* 装完后的自动刷新要等面板真的回来再刷。
         升级脚本是「停服务 → 卸载 → 安装 → 启动」，成功结论出现的那一刻服务
         往往正要停：这时立刻 location.reload() 等于主动撞进离线空窗，
         浏览器停在错误页上再也回不来。

         也不能把「刷新页面」当成唯一手段：手机 App 的 webview 会静默拦下
         location.reload()（不报错、不跳转，try/catch 兜不住），而「立即重新
         加载」按钮只在探测**失败**时才出现。探测成功但刷新被拦，正好落进两者
         之间 —— 既没刷新也没有按钮，遮罩停在「已更新到 vX，正在刷新…」。
         所以探到面板回来后先做一件不依赖跳转的事，再尝试刷新。 */
      reloadWhenBack: function (attempt) {
        const self = this;
        const n = Number(attempt) || 0;
        /* 每次探测给 3 秒上限：面板还在重启时连接可能一直挂着不返回，
           没有上限就永远走不到下面的 catch，退避重试和「立即重新加载」
           都出不来，遮罩就停在「已更新到 vX」不动。 */
        API.updateStatus({ timeout: 3000 }).then(function () {
          self.settleUpdateInPlace();
          try { location.reload(); } catch (e) { /* ignore */ }
        }).catch(function () {
          // 等太久就把「立即重新加载」放出来：浏览器若已停在断网错误页上，
          // 自动重试是回不来的，用户至少有一个按钮能自己再试一次。
          if (n >= 4) self.updateReloadReady = true;
          if (n >= 100) { try { location.reload(); } catch (e) { /* ignore */ } return; }
          setTimeout(function () { self.reloadWhenBack(n + 1); }, 800);
        });
      },
      /* 刷新被拦时的兜底：收起遮罩、把数据换成新进程的。
         全是普通接口调用，不依赖任何浏览器跳转能力，一定能做到。 */
      settleUpdateInPlace: function () {
        this.updateInstalling = false;
        this.updateReloadReady = false;
        // loadPrefs 自己吞异常，refresh 会 reject（busy 短路等），各自兜住
        this.loadPrefs();
        this.refresh(true).catch(function () {});
      },
      reloadNow: function () {
        try { location.reload(); } catch (e) { /* ignore */ }
      },
      /* ---------------- notifications ---------------- */
      loadNotify: async function () {
        try {
          /* 接口的 lang 参数不参与：typeMeta 里同时带双语表（labels_i18n /
             hints_i18n），切语言时面板自己挑，不必再打一次请求 */
          const r = await API.notify();
          if (r.settings) this.notifyCfg = r.settings;
          this.notifyChannels = r.channels || [];
          if (r.types && r.types.length) this.notifyTypes = r.types;
          /* 后端没下发 typeMeta 时保持空对象，表单会自动退回内置字段表 */
          this.notifyTypeMeta = (r && r.typeMeta) || {};
        } catch (e) {
          /* the section simply stays empty; nothing else depends on it */
        }
        this.loadNotifyLog();
      },
      /* delivery records live next to the channels: one row per attempt, so a
         silently failing webhook is visible instead of guesswork */
      loadNotifyLog: async function () {
        if (this.notifyLogLoading) return;
        this.notifyLogLoading = true;
        try {
          const r = await API.notifyLog(120);
          this.notifyLog = (r && r.records) || [];
          this.notifyLogTotal = r && r.total !== undefined ? r.total : this.notifyLog.length;
          if (r && r.max) this.notifyLogMax = r.max;
        } catch (e) {
          /* keep whatever is already on screen */
        } finally {
          this.notifyLogLoading = false;
          this.$nextTick(this.measureNotifyLog);
        }
      },
      /* 把列表高度锁在前 5 行的实际高度上，多余的在卡片内滚动 */
      measureNotifyLog: function () {
        const box = this.$refs.notifyLogList;
        if (!box) return;
        const rows = Array.prototype.slice.call(box.children, 0, NOTIFY_LOG_ROWS);
        if (!rows.length) {
          this.notifyLogHeight = 0;
          return;
        }
        let h = 0;
        rows.forEach(function (row) { h += row.getBoundingClientRect().height; });
        h += NOTIFY_LOG_GAP * (rows.length - 1);
        this.notifyLogHeight = Math.ceil(h);
      },
      notifyEventLabel: function (event) {
        const key = "notifyLog.event." + (event || "manual");
        const label = this.t(key);
        return label === key ? (event || "") : label;
      },
      askClearNotifyLog: function () {
        if (!this.notifyLog.length) return;
        const self = this;
        this.confirmBox = {
          title: this.t("notifyLog.clear"),
          text: this.t("notifyLog.clearConfirm"),
          okText: this.t("notifyLog.clear"),
          onOk: async function () {
            self.confirmBox = null;
            self.clearingNotifyLog = true;
            try {
              await API.clearNotifyLog();
              self.notifyLog = [];
              self.notifyLogTotal = 0;
              self.toast(self.t("notifyLog.cleared"));
            } catch (e) {
              self.toast(e.message, "err");
            } finally {
              self.clearingNotifyLog = false;
            }
          },
        };
      },
      /* 渠道类型显示名：后端 typeMeta 优先（它带着中英两份显示名），
         没有就退回 i18n，再没有就把类型名原样显示出来 */
      notifyTypeLabel: function (type) {
        const meta = this.notifyTypeMeta[type];
        if (meta) {
          const bi = this.lang === "en" ? meta.label_en : meta.label_zh;
          if (bi) return bi;
          if (meta.label) return meta.label;
        }
        const key = "notify.type." + type;
        const label = this.t(key);
        return label === key ? type : label;
      },
      saveNotifyFlag: async function (key, val) {
        const next = Object.assign({}, this.notifyCfg);
        next[key] = val;
        this.notifyCfg = next;
        try {
          const r = await API.notifySettings(next);
          if (r.settings) this.notifyCfg = r.settings;
        } catch (e) {
          this.toast(e.message, "err");
        }
      },
      /* 字段名清单：后端 typeMeta 优先，没有就用内置表兜底 */
      fieldNamesOf: function (type) {
        const meta = this.notifyTypeMeta[type];
        if (meta && meta.fields && meta.fields.length) return meta.fields.slice();
        return (CHANNEL_FIELDS[type] || []).map(function (d) { return d.name; });
      },
      secretNamesOf: function (type) {
        const meta = this.notifyTypeMeta[type];
        if (meta && meta.secrets) return meta.secrets.slice();
        return (CHANNEL_FIELDS[type] || [])
          .filter(function (d) { return d.secret; })
          .map(function (d) { return d.name; });
      },
      openChannelForm: function (ch) {
        const type = ch ? ch.type : (this.notifyTypes[0] || "bark");
        /* 先把所有内置字段铺成空值：切换渠道类型时已经填好的内容不会丢，
           新类型也不会因为缺 key 变成 v-model undefined */
        const cfg = {};
        CHANNEL_FIELD_NAMES.forEach(function (k) { cfg[k] = ""; });
        const secretSet = {};
        if (ch && ch.config) {
          /* 渠道自带的 secrets 最准；老后端没给这一项时退回类型定义里的密钥字段 */
          const secretNames = (ch.secrets && ch.secrets.length)
            ? ch.secrets
            : this.secretNamesOf(ch.type);
          Object.keys(ch.config).forEach(function (k) {
            const v = ch.config[k];
            /* 密钥字段回来的是「已保存」标记而不是真值，不能填进输入框，
               否则会被当成新值原样提交回去 */
            const isSecret = secretNames.indexOf(k) >= 0;
            if (isSecret) {
              secretSet[k] = !!v;
              cfg[k] = "";
            } else {
              cfg[k] = v === undefined || v === null ? "" : v;
            }
          });
        }
        this.channelForm = {
          id: ch ? ch.id : "",
          name: ch ? ch.name : "",
          type: type,
          /* 记住编辑前的类型：切换类型时用它判断「已保存」提示还作不作数——
             换了类型，旧类型的密钥标记跟新字段没有关系 */
          origType: ch ? ch.type : "",
          enabled: ch ? ch.enabled : true,
          config: cfg,
          secretSet: secretSet,
          secretSetOrig: Object.assign({}, secretSet),
        };
        this.ensureChannelFields(type);
      },
      /* 切换到别的渠道类型时，把该类型用到的字段补成空串 */
      ensureChannelFields: function (type) {
        if (!this.channelForm) return;
        const cfg = this.channelForm.config;
        this.fieldNamesOf(type).forEach(function (k) {
          if (cfg[k] === undefined || cfg[k] === null) cfg[k] = "";
        });
      },
      saveChannel: async function () {
        if (this.savingChannel || !this.channelForm) return;
        this.savingChannel = true;
        const f = this.channelForm;
        try {
          await API.saveChannel({
            id: f.id,
            name: f.name,
            type: f.type,
            enabled: f.enabled,
            config: f.config,
          });
          this.channelForm = null;
          await this.loadNotify();
          this.toast(this.t("notify.saved"));
        } catch (e) {
          this.toast(e.message, "err");
        } finally {
          this.savingChannel = false;
        }
      },
      removeChannel: function (ch) {
        const self = this;
        this.confirmBox = {
          title: this.t("notify.removeTitle"),
          text: this.t("notify.removeConfirm", { name: ch.name }),
          okText: this.t("notify.remove"),
          onOk: async function () {
            self.confirmBox = null;
            try {
              await API.deleteChannel(ch.id);
              await self.loadNotify();
              self.toast(self.t("notify.removed"));
            } catch (e) {
              self.toast(e.message, "err");
            }
          },
        };
      },
      testChannel: async function (ch) {
        this.testingChannel = ch.id;
        try {
          const r = await API.testChannel(ch.id);
          if (r && r.ok) {
            this.toast(this.t("notify.testOk", { name: ch.name }));
          } else {
            this.toast(this.t("notify.testFail", { v: (r && r.result && r.result.detail) || "" }), "err");
          }
        } catch (e) {
          this.toast(e.message, "err");
        } finally {
          this.testingChannel = "";
          this.loadNotifyLog();
        }
      },

      /* ---------------- charts ---------------- */
      sparkTick: function () {
        const s = this.stats || {};
        if (this.view === "dash" && this.speedChart) this.speedChart.push(s.dl_info_speed || 0, s.up_info_speed || 0);
        if (this.view === "stats" && this.statsChart) this.statsChart.push(s.dl_info_speed || 0, s.up_info_speed || 0);
        this.drawCharts();
      },

      drawCharts: function () {
        // no caption inside the donut - the bare count reads cleaner centred
        // The canvas elements live inside v-if templates, so every view switch
        // hands us a brand new element - re-bind the cached chart to it first,
        // otherwise the chart keeps drawing into the detached old canvas.
        if (this.view === "dash") {
          if (this.$refs.speedCanvas) {
            if (!this.speedChart) this.speedChart = new CHART.SpeedChart(this.$refs.speedCanvas, 90);
            else this.speedChart.attach(this.$refs.speedCanvas);
            this.speedChart.draw();
          }
          if (this.$refs.donutCanvas) CHART.drawDonut(this.$refs.donutCanvas, this.statusSegments, "");
        }
        if (this.view === "stats") {
          if (this.$refs.statsCanvas) {
            if (!this.statsChart) this.statsChart = new CHART.SpeedChart(this.$refs.statsCanvas, 90);
            else this.statsChart.attach(this.$refs.statsCanvas);
            this.statsChart.draw();
          }
          if (this.$refs.statsDonut) CHART.drawDonut(this.$refs.statsDonut, this.statusSegments, "");
        }
      },
    },
  }).mount("#app");
})();
