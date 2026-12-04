"use strict";

function homesData() {
  return homesState.data || {};
}

function homesIsBusy(name) {
  return !!(homesState.busy[name] || homesState.busy.all);
}

function homesSetBusy(name, value) {
  if (value) homesState.busy[name] = true;
  else delete homesState.busy[name];
  if (activeTab === "tools" && activeToolTab === "homes") renderActiveToolBody();
}

async function homesFetch() {
  try {
    const [dataResult, exportsResult] = await Promise.allSettled([
      jget("/api/homes"),
      jget("/api/homes/exports"),
    ]);
    if (dataResult.status === "rejected") throw dataResult.reason;
    homesState.data = dataResult.value || {};
    homesState.exports =
      exportsResult.status === "fulfilled" ? (exportsResult.value && exportsResult.value.items) || [] : [];
    homesState.loaded = true;
    homesState.error = "";
  } catch (e) {
    homesState.error = e.message || String(e);
  } finally {
    homesState.loading = false;
    if (activeTab === "tools" && activeToolTab === "homes") renderActiveToolBody();
  }
}

function homesRefresh() {
  if (homesState.loading) return;
  homesState.loading = true;
  homesState.error = "";
  if (activeTab === "tools" && activeToolTab === "homes") renderActiveToolBody();
  homesFetch();
}

function homesThumbUrl(url) {
  // The backend includes an APK/sample version in the URL, so the disk cache
  // can survive a Refresh and only invalidates when the source changes.
  return url || "";
}

function homesBadge(text, cls) {
  return textEl("span", "homebadge " + (cls || ""), text);
}

function homesThumb(url, alt, cls) {
  const box = el("div", "homethumb " + (cls || ""));
  if (url) {
    const img = document.createElement("img");
    img.src = homesThumbUrl(url);
    img.alt = alt || "";
    img.loading = "lazy";
    img.onerror = () => {
      img.remove();
      box.classList.add("homethumb-empty");
      box.textContent = "No preview";
    };
    box.appendChild(img);
  } else {
    box.classList.add("homethumb-empty");
    box.textContent = "No preview";
  }
  return box;
}

function homesStatusCard() {
  const data = homesData();
  const home = data.home || {};
  const root = data.root || {};
  const current = data.current || {};
  const card = el("section", "card");
  const head = el("div", "appstoolhead");
  const copy = el("div");
  copy.appendChild(el("h3", null, "Home environments"));
  copy.appendChild(el("p", "muted cardnote", "Experimental: manages Samsung Home's undocumented downloadable-environment format. Stock environments are not modified."));
  head.appendChild(copy);
  const actions = el("div", "toolbar");
  const refresh = el(
    "button",
    "toolbtn",
    homesState.loading ? "Loading..." : (homesState.loaded ? "Refresh" : "Load")
  );
  refresh.type = "button";
  refresh.disabled = homesState.loading;
  refresh.onclick = homesRefresh;
  actions.appendChild(refresh);
  const picker = el("button", "toolbtn", "Open environment picker");
  picker.type = "button";
  picker.disabled = homesIsBusy("picker");
  picker.onclick = () => homesOpenPicker();
  actions.appendChild(picker);
  const create = el("button", "toolbtn", "Import .gxrhome");
  create.type = "button";
  create.disabled = !root.active || homesIsBusy("import");
  create.onclick = homesImportOpen;
  actions.appendChild(create);
  head.appendChild(actions);
  card.appendChild(head);

  const grid = el("div", "home-status-grid");
  const rootState = root.active ? "Active" : "Unavailable";
  grid.appendChild(homesStatusItem("Root access", rootState, root.active ? "good" : "bad"));
  grid.appendChild(homesStatusItem("Home", home.installed ? (home.version_name || "installed") : "not found", home.installed ? "good" : "bad"));
  const appliedEnv = (data.environments || []).find(item => item.applied);
  const currentLabel = current.packageName
    ? (appliedEnv ? appliedEnv.display_name : (current.envName || current.packageName)) +
      (current.theme ? " · " + current.theme : "")
    : "unknown";
  grid.appendChild(homesStatusItem("Current", currentLabel, "idle"));
  const freeze = !!data.freeze;
  const freezeItem = homesStatusItem("Store refresh", freeze ? "frozen" : "not frozen", freeze ? "good" : "sev-warning");
  const toggle = el("button", "toolbtn small", freeze ? "Unfreeze" : "Freeze");
  toggle.type = "button";
  toggle.disabled = homesIsBusy("freeze") || !root.active;
  if (!root.active) toggle.title = "Root required";
  toggle.onclick = () => homesConfirmFreeze(!freeze);
  freezeItem.appendChild(toggle);
  grid.appendChild(freezeItem);
  card.appendChild(grid);

  for (const warning of data.warnings || []) {
    const row = textEl("div", "home-warning", "⚠ " + warning);
    card.appendChild(row);
  }
  if (!root.active) {
    card.appendChild(
      el(
        "div",
        "home-warning",
        "Root is required to import, deploy, remove or freeze homes. Without it you can still browse the environment list and open the picker.",
      ),
    );
  }
  return card;
}

function homesStatusItem(label, value, cls) {
  const item = el("div", "home-status-item");
  item.appendChild(textEl("span", "home-status-label", label));
  item.appendChild(textEl("span", "home-status-value " + (cls || ""), value));
  return item;
}

function homesSampleCard() {
  const data = homesData();
  const sample = data.sample || {};
  const deployed = !!sample.deployed;
  const applied = deployed && !!sample.package && (data.current || {}).packageName === sample.package;
  const rootActive = !!(data.root || {}).active;
  const card = el("section", "card home-sample-card");
  const thumb = homesThumb("/api/homes/thumbnail?source=sample", sample.displayName || "Black Void", "large");
  card.appendChild(thumb);
  const body = el("div", "home-sample-body");
  const title = el("div", "home-sample-title");
  title.appendChild(textEl("h3", null, sample.displayName || "Black Void"));
  title.appendChild(homesBadge(deployed ? "Deployed" : "Sample", deployed ? "good" : "idle"));
  body.appendChild(title);
  body.appendChild(el("p", "muted cardnote", "A generated, data-only black-cube environment. It proves the downloadable deployment path without touching stock environments."));
  if (sample.package) {
    const meta = el("div", "home-meta");
    meta.appendChild(textEl("span", null, sample.package + " · " + (sample.environment || "blackvoid") + " · v" + (sample.versionCode || 1)));
    body.appendChild(meta);
  }
  const actions = el("div", "toolbar");
  if (!deployed) {
    const deploy = el("button", "primary", homesIsBusy("sample") ? "Deploying..." : "Deploy Black Void");
    deploy.type = "button";
    deploy.disabled = homesIsBusy("sample") || !rootActive;
    if (!rootActive) deploy.title = "Root required";
    deploy.onclick = () => homesConfirmDeploy();
    actions.appendChild(deploy);
  } else {
    if (applied) {
      body.appendChild(
        textEl("div", "muted cardnote", "Applied — switch to another environment in the headset picker before removing."),
      );
    } else {
      const remove = el("button", "toolbtn danger", homesIsBusy("sample") ? "Removing..." : "Remove Black Void");
      remove.type = "button";
      remove.disabled = homesIsBusy("sample") || !rootActive;
      if (!rootActive) remove.title = "Root required";
      remove.onclick = () => homesConfirmRemove();
      actions.appendChild(remove);
    }
    const pick = el("button", "toolbtn", "Open picker");
    pick.type = "button";
    pick.onclick = () => homesOpenPicker();
    actions.appendChild(pick);
  }
  body.appendChild(actions);
  card.appendChild(body);
  card.appendChild(el("div", "home-or", "or"));
  card.appendChild(homesImportCard());
  return card;
}

function homesImportCard() {
  const data = homesData();
  const rootActive = !!(data.root || {}).active;
  const wrap = el("div", "home-import");
  wrap.appendChild(el("h3", null, "Import a home"));
  wrap.appendChild(el("p", "muted cardnote", "Drop a .gxrhome bundle built by GXR Home Creator, or choose one from this PC."));
  if (!rootActive) {
    wrap.appendChild(
      el("div", "home-warning", "Root is required to import and deploy a home. Browsing and the picker still work without root."),
    );
  }
  const drop = el("div", "install-drop");
  drop.tabIndex = 0;
  drop.title = rootActive ? "Choose a .gxrhome bundle" : "Root required to import a home";
  drop.appendChild(textEl("div", "install-drop-title", "Drop a .gxrhome here"));
  drop.appendChild(textEl("div", "muted", "The bundle contains the signed APK, manifest, thumbnail and project."));
  const choose = el("button", "toolbtn", "Choose .gxrhome");
  choose.type = "button";
  choose.disabled = !rootActive || homesIsBusy("import");
  if (!rootActive) choose.title = "Root required";
  choose.onclick = event => {
    event.stopPropagation();
    homesImportOpen();
  };
  const actions = el("div", "install-drop-actions");
  actions.appendChild(choose);
  drop.appendChild(actions);
  drop.onclick = () => { if (!choose.disabled) homesImportOpen(); };
  drop.addEventListener("dragover", event => {
    event.preventDefault();
    drop.classList.add("dragging");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("dragging"));
  drop.addEventListener("drop", event => {
    event.preventDefault();
    drop.classList.remove("dragging");
    if (choose.disabled) return;
    const files = event.dataTransfer ? [...event.dataTransfer.files] : [];
    if (files.length > 1) {
      showToast({
        title: "Import one home at a time",
        message: "Drop a single .gxrhome bundle.",
        type: "warning",
      });
      return;
    }
    if (files.length) homesImportUpload(files[0]);
  });
  wrap.appendChild(drop);
  return wrap;
}

function homesEnvironmentCard(env) {
  const card = el("article", "home-card" + (env.applied ? " applied" : ""));
  card.appendChild(homesThumb(env.thumbnail_url, env.display_name, "tile"));
  const body = el("div", "home-card-body");
  const title = el("div", "home-card-title");
  title.appendChild(textEl("h4", null, env.display_name || env.name || "Unnamed"));
  if (env.applied) title.appendChild(homesBadge("Applied", "good"));
  body.appendChild(title);
  const badges = el("div", "home-card-badges");
  badges.appendChild(homesBadge(env.source_label || env.source || "Unknown", env.source === "custom" ? "custom" : "idle"));
  if (env.installed) badges.appendChild(homesBadge("Installed", "idle"));
  if ((env.variants || []).length) badges.appendChild(homesBadge((env.variants || []).join(" / "), "idle"));
  body.appendChild(badges);
  body.appendChild(textEl("div", "home-card-id muted", (env.package || "") + (env.name ? " · " + env.name : "")));
  if (env.removable) {
    const rootActive = !!(homesData().root || {}).active;
    const actions = el("div", "toolbar");
    if (env.applied) {
      body.appendChild(
        textEl("div", "muted cardnote", "Applied — switch to another environment in the headset picker before removing."),
      );
      const pick = el("button", "toolbtn small", "Open picker");
      pick.type = "button";
      pick.onclick = () => homesOpenPicker();
      actions.appendChild(pick);
    } else {
      const remove = el("button", "toolbtn danger small", "Remove");
      remove.type = "button";
      remove.disabled = homesIsBusy("remove:" + env.package) || !rootActive;
      if (!rootActive) remove.title = "Root required";
      remove.onclick = () => homesConfirmRemoveEnvironment(env);
      actions.appendChild(remove);
    }
    body.appendChild(actions);
  }
  card.appendChild(body);
  return card;
}

function homesEnvironmentsCard() {
  const data = homesData();
  const card = el("section", "card");
  const head = el("div", "appstoolhead");
  const copy = el("div");
  copy.appendChild(el("h3", null, "Available homes"));
  copy.appendChild(el("p", "muted cardnote", "Built-in, installed, store and deployed environments as Home sees them. Apply changes in the headset picker."));
  head.appendChild(copy);
  card.appendChild(head);
  const rows = data.environments || [];
  if (!rows.length) {
    card.appendChild(el("p", "muted", data.home && data.home.installed ? "No environments were found." : "Samsung Home was not found on this device."));
    return card;
  }
  const grid = el("div", "home-grid");
  rows.forEach(env => grid.appendChild(homesEnvironmentCard(env)));
  card.appendChild(grid);
  return card;
}

function homesExportsCard() {
  const items = homesState.exports || [];
  const card = el("section", "card");
  const head = el("div", "appstoolhead");
  const copy = el("div");
  copy.appendChild(el("h3", null, "Exports on this PC"));
  copy.appendChild(el("p", "muted cardnote", "Bundles in homes/exports. Install or update them here without importing the file again."));
  head.appendChild(copy);
  card.appendChild(head);
  if (!items.length) {
    card.appendChild(el("p", "muted", "No .gxrhome exports were found."));
    return card;
  }
  const grid = el("div", "home-grid");
  items.forEach(item => grid.appendChild(homesExportCard(item)));
  card.appendChild(grid);
  return card;
}

function homesExportCard(item) {
  const card = el("article", "home-card");
  card.appendChild(homesThumb(item.thumbnail_url, item.display_name, "tile"));
  const body = el("div", "home-card-body");
  const title = el("div", "home-card-title");
  title.appendChild(textEl("h4", null, item.display_name || item.name));
  if (item.status === "installed") title.appendChild(homesBadge("Installed", "good"));
  else if (item.status === "update") title.appendChild(homesBadge("Update available", "warn"));
  else if (item.status === "missing") title.appendChild(homesBadge("Not installed", "idle"));
  else title.appendChild(homesBadge("Status unknown", "idle"));
  if (item.applied) title.appendChild(homesBadge("Applied", "good"));
  body.appendChild(title);
  const badges = el("div", "home-card-badges");
  badges.appendChild(homesBadge(item.environment || "export", "custom"));
  if (item.version_name || item.version_code) {
    badges.appendChild(homesBadge("v" + (item.version_name || item.version_code), "idle"));
  }
  if ((item.variants || []).length) badges.appendChild(homesBadge(item.variants.join(" / "), "idle"));
  body.appendChild(badges);
  body.appendChild(textEl("div", "home-card-id muted", item.package || item.name));
  if ((item.status === "missing" || item.status === "update") && !item.applied) {
    const rootActive = !!(homesData().root || {}).active;
    const actions = el("div", "toolbar");
    const install = el("button", "primary", item.status === "update" ? "Update" : "Install");
    install.type = "button";
    install.disabled = !rootActive || homesIsBusy("import");
    if (!rootActive) install.title = "Root required";
    install.onclick = () => homesInstallExport(item);
    actions.appendChild(install);
    body.appendChild(actions);
  } else if (item.applied && item.status === "update") {
    body.appendChild(
      textEl("div", "muted cardnote", "Applied — switch to another environment in the headset picker before updating."),
    );
  }
  card.appendChild(body);
  return card;
}

function homesRecoveryCard() {
  const data = homesData();
  const card = el("section", "card");
  card.appendChild(el("h3", null, "Safety and recovery"));
  card.appendChild(el("p", "muted cardnote",
    "Deployment writes only inside Home's private data and device-protected preferences. It does not install, uninstall, disable or clear any app. Backups are taken before every change."));
  const details = el("details", "home-details");
  details.appendChild(el("summary", null, "Current Home paths and state"));
  const pre = textEl("pre", "diag-evidence", [
    "Home: " + ((data.home || {}).apk_path || "not found"),
    "Data: /data/user/0/com.samsung.android.app.xr.home",
    "Prefs: /data/user_de/0/com.samsung.android.app.xr.home/shared_prefs",
    "Freeze timestamp: " + (data.last_update_time || 0),
    "Server entries: " + ((data.server_entries || []).length),
  ].join("\n"));
  details.appendChild(pre);
  card.appendChild(details);
  const cache = data.thumbnail_cache || {};
  const cacheRow = el("div", "home-cache-row");
  const cacheText = el("div", "muted",
    "Thumbnail cache on this PC: " + (cache.files || 0) + " files · " + homesBytes(cache.bytes || 0) + ".");
  cacheRow.appendChild(cacheText);
  const clear = el("button", "toolbtn small", homesIsBusy("cache") ? "Clearing..." : "Clear thumbnail cache");
  clear.type = "button";
  clear.disabled = homesIsBusy("cache");
  clear.onclick = homesClearCache;
  cacheRow.appendChild(clear);
  card.appendChild(cacheRow);
  return card;
}

function homesBytes(bytes) {
  if (!bytes) return "0 B";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

async function homesClearCache() {
  homesSetBusy("cache", true);
  try {
    const result = await jpost("/api/homes/thumbnails/clear", {});
    const message = "Removed " + (result.removed || 0) + " cached thumbnail file(s).";
    showToast({ title: "Thumbnail cache cleared", message, type: "success" });
    await homesFetch();
  } catch (e) {
    showToast({ title: "Could not clear cache", message: e.message || String(e), type: "error" });
  } finally {
    homesSetBusy("cache", false);
    if (activeTab === "tools" && activeToolTab === "homes") renderActiveToolBody();
  }
}

function homesIntroCard() {
  const card = el("section", "card");
  const head = el("div", "appstoolhead");
  const copy = el("div");
  copy.appendChild(el("h3", null, "Home environments"));
  copy.appendChild(el("p", "muted cardnote",
    "Loads the current Samsung Home environment list from the headset. Root is required for downloaded and custom homes."));
  head.appendChild(copy);
  const load = el("button", "primary", homesState.loading ? "Loading..." : "Load home environments");
  load.type = "button";
  load.disabled = homesState.loading;
  load.onclick = homesRefresh;
  head.appendChild(load);
  card.appendChild(head);
  if (homesState.error) {
    const error = el("div", "home-notice error");
    error.appendChild(textEl("div", null, homesState.error));
    error.appendChild(el("div", "muted cardnote", "Check the headset connection, then load again."));
    card.appendChild(error);
  } else if (homesState.loading) {
    card.appendChild(el("p", "muted", "Waiting for ADB and reading Home preferences..."));
  } else {
    card.appendChild(el("p", "muted", "Nothing has been read from the headset yet."));
  }
  return card;
}

function renderHomesTool(host) {
  if (!homesState.loaded) {
    host.appendChild(homesIntroCard());
    return;
  }
  if (homesState.error) {
    const error = el("div", "home-notice error");
    error.appendChild(textEl("div", null, homesState.error));
    const retry = el("button", "toolbtn", "Retry");
    retry.type = "button";
    retry.onclick = homesRefresh;
    error.appendChild(retry);
    host.appendChild(error);
  }
  host.appendChild(homesStatusCard());
  host.appendChild(homesSampleCard());
  host.appendChild(homesEnvironmentsCard());
  host.appendChild(homesExportsCard());
  host.appendChild(homesRecoveryCard());
}

async function homesPost(url, body, busyName) {
  homesSetBusy(busyName || "all", true);
  try {
    const result = await jpost(url, body || {});
    return result || {};
  } catch (e) {
    showToast({ title: "Home action failed", message: e.message || String(e), type: "error" });
    throw e;
  } finally {
    homesSetBusy(busyName || "all", false);
  }
}

async function homesOpenPicker() {
  homesSetBusy("picker", true);
  try {
    await jpost("/api/homes/open-picker", {});
    showToast({ title: "Environment picker opened", message: "Choose a home on the headset.", type: "success" });
  } catch (e) {
    showToast({ title: "Could not open the picker", message: e.message || String(e), type: "error" });
  } finally {
    homesSetBusy("picker", false);
    if (activeTab === "tools" && activeToolTab === "homes") renderActiveToolBody();
  }
}

function homesConfirmModal(id, title, description, actionLabel, onConfirm, options) {
  closeModal(id);
  const dialog = openModal(id, "home-confirm", () => closeModal(id), title);
  const head = el("div", "modal-head");
  head.appendChild(textEl("h3", null, title));
  const close = el("button", "toolbtn", "✕");
  close.type = "button";
  close.onclick = () => closeModal(id);
  head.appendChild(close);
  dialog.appendChild(head);
  if (description) dialog.appendChild(textEl("p", "modal-desc", description));
  let checkbox = null;
  if (options && options.freeze !== undefined) {
    const label = el("label", "home-check");
    checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = !!options.freeze;
    label.appendChild(checkbox);
    label.appendChild(textEl("span", null, "Freeze Galaxy Store environment-list refresh"));
    dialog.appendChild(label);
    dialog.appendChild(el("p", "muted cardnote", "Recommended while custom homes are deployed. Turning it off lets Home replace server_data on its next refresh."));
  }

  let planHost = null;
  let planSeq = 0;
  async function loadPlan() {
    if (!planHost) return;
    const seq = ++planSeq;
    planHost.replaceChildren(textEl("p", "muted", "Loading commands..."));
    try {
      const plan = await jpost("/api/homes/plan", {
        action: options.planAction,
        freeze: checkbox ? checkbox.checked : !!options.planFreeze,
        package: options.planPackage || "",
        environment: options.planEnvironment || "",
        thumbnail: options.planThumbnail || "",
      });
      if (seq !== planSeq) return;
      const lines = [];
      (plan.steps || []).forEach(step => {
        lines.push("# " + step.label);
        (step.commands || []).forEach(command => lines.push(command));
        lines.push("");
      });
      const body = el("div");
      body.appendChild(copyablePre(lines.join("\n").trim(), ""));
      (plan.notes || []).forEach(note => body.appendChild(textEl("p", "muted cardnote", note)));
      planHost.replaceChildren(body);
    } catch (e) {
      if (seq !== planSeq) return;
      planHost.replaceChildren(textEl("p", "muted", "Could not load commands: " + (e.message || String(e))));
    }
  }
  if (options && options.planAction) {
    const commandBox = document.createElement("details");
    commandBox.className = "settingcommands";
    commandBox.open = true;
    const summary = document.createElement("summary");
    summary.textContent = "ADB commands";
    commandBox.appendChild(summary);
    planHost = el("div");
    commandBox.appendChild(planHost);
    dialog.appendChild(commandBox);
    if (checkbox) checkbox.addEventListener("change", loadPlan);
    loadPlan();
  }

  const actions = el("div", "modal-actions");
  const cancel = el("button", "toolbtn", "Cancel");
  cancel.type = "button";
  cancel.onclick = () => closeModal(id);
  actions.appendChild(cancel);
  const confirm = el("button", "primary", actionLabel);
  confirm.type = "button";
  confirm.onclick = () => {
    closeModal(id);
    onConfirm({ freeze: checkbox ? checkbox.checked : undefined });
  };
  actions.appendChild(confirm);
  dialog.appendChild(actions);
  return dialog;
}

function homesConfirmDeploy() {
  homesConfirmModal(
    "homes-deploy-modal",
    "Deploy Black Void?",
    "Requires root. Home will be stopped briefly and restarted. The headset display may flicker. Only Home's private data and preferences change; stock environments are untouched.",
    "Deploy sample",
    opts => homesDeploySample(opts.freeze),
    { freeze: true, planAction: "deploy" }
  );
}

async function homesDeploySample(freeze) {
  try {
    const result = await homesPost("/api/homes/sample/deploy", { confirm: true, freeze, open_picker: true }, "sample");
    const message = "Black Void deployed. Select it in the headset environment picker.";
    showToast({ title: "Black Void deployed", message, type: "success" });
    await homesFetch();
  } catch (e) {
    // homesPost already set the error.
  }
}

function homesConfirmRemove() {
  homesConfirmModal(
    "homes-remove-modal",
    "Remove Black Void?",
    "Requires root. The sample APK, signature preference, thumbnail and server entry will be removed. If Black Void is currently applied, switch to another environment in the headset picker first.",
    "Remove sample",
    () => homesRemoveSample(),
    { planAction: "remove" }
  );
}

async function homesRemoveSample() {
  try {
    await homesPost("/api/homes/sample/remove", { confirm: true }, "sample");
    showToast({ title: "Black Void removed", message: "Black Void was removed.", type: "success" });
    await homesFetch();
  } catch (e) {
    // homesPost already set the error.
  }
}

function homesConfirmRemoveEnvironment(env) {
  const title = "Remove " + (env.display_name || env.name || env.package) + "?";
  homesConfirmModal(
    "homes-remove-env-modal",
    title,
    "This removes the manager-managed APK, signature preference, thumbnail and server entry. Requires root. Switch away from it in the headset picker first if it is applied.",
    "Remove",
    () => homesRemoveEnvironment(env),
    {
      planAction: "remove",
      planPackage: env.package,
      planEnvironment: env.name,
      planThumbnail: env.thumbnail || "",
    }
  );
}

async function homesRemoveEnvironment(env) {
  try {
    await homesPost("/api/homes/remove", { confirm: true, package: env.package }, "remove:" + env.package);
    showToast({ title: "Home removed", message: "The custom home was removed.", type: "success" });
    await homesFetch();
  } catch (e) {
    // homesPost already set the error.
  }
}

function homesConfirmFreeze(enabled) {
  homesConfirmModal(
    "homes-freeze-modal",
    enabled ? "Freeze store refresh?" : "Unfreeze store refresh?",
    enabled
      ? "Requires root. Home will stop briefly. The environment list will keep custom entries across Home's normal daily store refresh."
      : "Requires root. Home will stop briefly. Its next store refresh can replace server_data and remove custom entries from the picker. APK files stay on the device and can be re-deployed.",
    enabled ? "Freeze" : "Unfreeze",
    () => homesSetFreeze(enabled),
    { planAction: "freeze", planFreeze: enabled }
  );
}

async function homesSetFreeze(enabled) {
  try {
    await homesPost("/api/homes/freeze", { enabled, confirm: true }, "freeze");
    const message = enabled ? "Store refresh is frozen." : "Store refresh is unfrozen.";
    showToast({ title: "Store refresh updated", message, type: "success" });
    await homesFetch();
  } catch (e) {
    // homesPost already set the error.
  }
}

function closeHomesConfirm() {
  closeModal("homes-deploy-modal");
  closeModal("homes-remove-modal");
  closeModal("homes-remove-env-modal");
  closeModal("homes-freeze-modal");
  closeHomesImport();
}

// ---------------------------------------------------------------- import

function homesImportState() {
  if (!homesState.homeImport) {
    homesState.homeImport = {
      preview: null,
      busy: "",
      error: "",
      freeze: true,
      commandSeq: 0,
      commandHost: null,
      commandTimer: null,
      uploadSeq: 0,
    };
  }
  return homesState.homeImport;
}

function homesImportDialog() {
  const host = document.getElementById("homes-import-modal");
  return host ? host.querySelector(".modal-card") : null;
}

function closeHomesImport() {
  const s = homesState.homeImport;
  if (s && s.busy === "deploy") return;
  if (s) {
    clearTimeout(s.commandTimer);
    s.commandSeq += 1;
    s.uploadSeq += 1;
    s.preview = null;
    s.busy = "";
    s.commandHost = null;
  }
  closeModal("homes-import-modal");
}

function homesImportOpen() {
  const s = homesImportState();
  if (s.busy) return;
  if (s.preview) {
    homesImportRender();
    return;
  }
  const input = document.createElement("input");
  input.type = "file";
  input.multiple = false;
  input.accept = ".gxrhome,application/zip";
  input.style.display = "none";
  document.body.appendChild(input);
  input.onchange = () => {
    const file = input.files && input.files[0];
    input.remove();
    if (file) homesImportUpload(file);
  };
  input.click();
}

async function homesImportStage(noticeTitle, noticeMessage, request, errorTitle) {
  const s = homesImportState();
  if (s.busy) {
    showToast({
      title: "Import already running",
      message: "Wait for the current .gxrhome bundle to finish reading.",
      type: "warning",
    });
    return;
  }
  s.error = "";
  s.preview = null;
  s.uploadSeq += 1;
  const seq = s.uploadSeq;
  s.busy = "upload";
  homesSetBusy("import", true);
  const notice = showToast({
    title: noticeTitle,
    message: noticeMessage,
    type: "info",
    persistent: true,
  });
  try {
    const response = await request();
    if (!response.ok) throw new Error(await apiError(response));
    const preview = await response.json();
    if (seq !== s.uploadSeq) return;
    s.preview = preview;
    s.freeze = !!homesData().freeze;
    homesImportRender();
  } catch (e) {
    if (seq !== s.uploadSeq) return;
    s.error = e.message || String(e);
    showToast({ title: errorTitle, message: s.error, type: "error" });
    homesImportRender();
  } finally {
    dismissToast(notice);
    if (seq === s.uploadSeq) {
      s.busy = "";
      homesSetBusy("import", false);
    }
  }
}

async function homesImportUpload(file) {
  if (!file) return;
  await homesImportStage(
    "Reading bundle",
    file.name,
    () =>
      fetch("/api/homes/import/upload", {
        method: "POST",
        headers: {
          "Content-Type": "application/zip",
          "X-GXR-Profiler-Token": API_TOKEN,
          "X-GXR-Filename": file.name,
        },
        body: file,
      }),
    "Could not read bundle",
  );
}

async function homesInstallExport(item) {
  await homesImportStage(
    "Reading export",
    item.name,
    () =>
      fetch("/api/homes/exports/stage", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-GXR-Profiler-Token": API_TOKEN,
        },
        body: JSON.stringify({ name: item.name }),
      }),
    "Could not read export",
  );
}

function homesImportRender() {
  const s = homesImportState();
  const preview = s.preview;
  if (!preview) return;
  let dialog = homesImportDialog();
  if (!dialog) {
    dialog = openModal("homes-import-modal", "home-pano-card", closeHomesImport, "Import home");
  }
  dialog.replaceChildren();

  const head = el("div", "modal-head");
  head.appendChild(textEl("h3", null, "Import home bundle"));
  const close = el("button", "toolbtn", "✕");
  close.type = "button";
  close.disabled = s.busy === "deploy";
  close.onclick = closeHomesImport;
  head.appendChild(close);
  dialog.appendChild(head);

  dialog.appendChild(textEl("p", "modal-desc",
    "A .gxrhome file is a ZIP containing home.apk, home.json, thumbnail.png, project.json and previews. Review it, then upload it to the headset."));
  if (s.error) {
    const error = el("div", "home-notice error");
    error.appendChild(textEl("div", null, s.error));
    dialog.appendChild(error);
  }

  const manifest = preview.manifest || {};
  const layout = el("div", "home-pano-layout");
  const left = el("div");
  const img = document.createElement("img");
  img.className = "home-pano-preview";
  img.alt = manifest.displayName || "Home thumbnail";
  img.src = preview.thumbnail_url || "";
  left.appendChild(img);
  left.appendChild(textEl("div", "muted cardnote",
    (manifest.versionName || "1.0") + " · " + ((manifest.size || 0) / 1024 / 1024).toFixed(2) + " MB APK"));
  layout.appendChild(left);

  const form = el("div", "home-pano-form");
  form.appendChild(textEl("h3", null, manifest.displayName || "Unnamed home"));
  form.appendChild(textEl("div", "muted cardnote", manifest.package || ""));
  form.appendChild(textEl("div", "muted cardnote",
    "Environment: " + (manifest.environment || "?") + " · Variants: " +
    ((manifest.variants || []).map(item => item.name).join(", ") || "none")));
  if (manifest.auto) {
    form.appendChild(textEl("div", "muted cardnote",
      "Auto theme: Home switches between day and night at 05:00 and 18:00 local time."));
  }
  const variants = manifest.variants || [];
  variants.forEach(variant => {
    const parts = [variant.name, variant.kind || "panorama"];
    if (variant.audioCodec) parts.push(variant.audioCodec === "opus" ? "Opus audio" : "Vorbis audio");
    if (variant.audioConverted) parts.push("converted to 4-channel ambisonic");
    else if (variant.audioChannels === 4) parts.push("4-channel ambisonic");
    if (variant.animationName) parts.push("animation " + variant.animationName);
    form.appendChild(textEl("div", "muted cardnote", parts.join(" · ")));
  });
  (preview.warnings || []).forEach(warning => {
    form.appendChild(textEl("div", "home-warning", warning));
  });

  const freezeLabel = el("label", "home-check");
  const freeze = document.createElement("input");
  freeze.type = "checkbox";
  freeze.checked = !!s.freeze;
  freeze.onchange = () => {
    s.freeze = freeze.checked;
    homesImportScheduleCommands();
  };
  freezeLabel.appendChild(freeze);
  freezeLabel.appendChild(textEl("span", null, "Freeze Galaxy Store environment-list refresh"));
  form.appendChild(freezeLabel);

  const commandBox = document.createElement("details");
  commandBox.className = "settingcommands";
  const summary = document.createElement("summary");
  summary.textContent = "ADB commands";
  commandBox.appendChild(summary);
  s.commandHost = el("div");
  commandBox.appendChild(s.commandHost);
  form.appendChild(commandBox);
  layout.appendChild(form);
  dialog.appendChild(layout);
  homesImportScheduleCommands();

  const actions = el("div", "modal-actions");
  const cancel = el("button", "toolbtn", "Cancel");
  cancel.type = "button";
  cancel.disabled = s.busy === "deploy";
  if (s.busy === "deploy") cancel.title = "Upload in progress";
  cancel.onclick = closeHomesImport;
  const deploy = el("button", "primary", s.busy === "deploy" ? "Uploading..." : "Upload to headset");
  deploy.type = "button";
  deploy.disabled = s.busy === "deploy";
  deploy.onclick = homesImportDeploy;
  actions.appendChild(cancel);
  actions.appendChild(deploy);
  dialog.appendChild(actions);
  if (s.busy === "deploy") {
    dialog.appendChild(textEl("p", "home-pano-status", "Writing the home APK and updating Home preferences..."));
  }
}

function homesImportScheduleCommands() {
  const s = homesImportState();
  clearTimeout(s.commandTimer);
  s.commandTimer = setTimeout(homesImportRefreshCommands, 350);
}

async function homesImportRefreshCommands() {
  const s = homesImportState();
  const manifest = s.preview && s.preview.manifest;
  if (!s.commandHost || !manifest) return;
  const seq = ++s.commandSeq;
  s.commandHost.replaceChildren(textEl("p", "muted", "Loading commands..."));
  try {
    const plan = await jpost("/api/homes/plan", {
      action: "deploy",
      freeze: s.freeze,
      package: manifest.package || "",
      environment: manifest.environment || "",
      thumbnail: manifest.thumbnail || ((manifest.environment || "home") + ".png"),
    });
    if (seq !== s.commandSeq || !s.commandHost) return;
    const lines = [];
    (plan.steps || []).forEach(step => {
      lines.push("# " + step.label);
      (step.commands || []).forEach(command => lines.push(command));
      lines.push("");
    });
    const body = el("div");
    body.appendChild(copyablePre(lines.join("\n").trim(), ""));
    (plan.notes || []).forEach(note => body.appendChild(textEl("p", "muted cardnote", note)));
    s.commandHost.replaceChildren(body);
  } catch (e) {
    if (seq !== s.commandSeq || !s.commandHost) return;
    s.commandHost.replaceChildren(textEl("p", "muted", "Commands unavailable: " + (e.message || String(e))));
  }
}

async function homesImportDeploy() {
  const s = homesImportState();
  if (!s.preview || s.busy) return;
  const importId = s.preview.import_id;
  const name = (s.preview.manifest && s.preview.manifest.displayName) || "Home";
  s.busy = "deploy";
  s.error = "";
  homesImportRender();
  try {
    await jpost("/api/homes/import/deploy", {
      import_id: importId,
      confirm: true,
      freeze: s.freeze,
      open_picker: true,
    });
    s.busy = "";
    if (s.preview && s.preview.import_id === importId) {
      closeHomesImport();
    }
    const message = name + " was uploaded. Select it in the headset environment picker.";
    showToast({ title: "Home imported", message, type: "success" });
    await homesFetch();
  } catch (e) {
    s.busy = "";
    if (s.preview && s.preview.import_id === importId) {
      s.error = e.message || String(e);
      homesImportRender();
    }
    showToast({ title: "Home import failed", message: e.message || String(e), type: "error" });
  }
}
