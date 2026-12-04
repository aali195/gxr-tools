"use strict";

const CREATOR_KINDS = {
  panorama: {
    label: "Panorama",
    title: "Panorama",
    noun: "a 2:1 panorama",
    hint: "JPG, PNG or WebP, at least 1024px wide",
    accept: ".jpg,.jpeg,.png,.webp",
    extensions: [".jpg", ".jpeg", ".png", ".webp"],
    wide: true,
  },
  thumbnail: {
    label: "Thumbnail",
    title: "Picker thumbnail",
    noun: "a thumbnail",
    hint: "PNG, JPG or WebP, 512px recommended",
    accept: ".png,.jpg,.jpeg,.webp",
    extensions: [".png", ".jpg", ".jpeg", ".webp"],
  },
  ambient: {
    label: "Ambient sound",
    title: "Ambient sound",
    noun: "an OGG or Opus file",
    hint: "OGG Vorbis or Opus (.ogg, .opus)",
    accept: ".ogg,.opus",
    extensions: [".ogg", ".opus"],
  },
};

const CREATOR_PREVIEW_TABS = [
  { id: "panorama", label: "Panorama", asset: "panorama" },
  { id: "audio", label: "Audio", asset: "ambient" },
  { id: "thumbnail", label: "Card", asset: "thumbnail" },
];

const creatorState = {
  data: null,
  loading: true,
  error: "",
  busy: "",
  variant: "",
  preview: "panorama",
  yaw: null,
  previewKey: "",
  previewSeq: 0,
  modal: null,
};

function applyCreatorSchema(schema) {
  if (!schema || !schema.kinds) return;
  Object.keys(schema.kinds).forEach(kind => {
    if (CREATOR_KINDS[kind]) {
      CREATOR_KINDS[kind] = { ...CREATOR_KINDS[kind], ...schema.kinds[kind] };
    }
  });
}

const creatorPreviewReady = new Promise(resolve => {
  if (window.GXRCreatorPreview) {
    resolve(window.GXRCreatorPreview);
    return;
  }
  const timer = setTimeout(() => resolve(null), 6000);
  window.addEventListener(
    "gxr-preview-ready",
    () => {
      clearTimeout(timer);
      resolve(window.GXRCreatorPreview);
    },
    { once: true },
  );
});

function creatorApiError(response) {
  return apiError(response).catch(error => String(error));
}

function creatorBytes(bytes) {
  const value = Number(bytes) || 0;
  if (value < 1024) return value + " B";
  const units = ["KB", "MB", "GB"];
  let size = value / 1024;
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  return (size >= 10 ? size.toFixed(0) : size.toFixed(1)) + " " + units[index];
}

function creatorRelative(seconds) {
  const stamp = Number(seconds) * 1000;
  if (!Number.isFinite(stamp) || stamp <= 0) return "";
  const delta = Date.now() - stamp;
  if (delta < 60_000) return "just now";
  if (delta < 3_600_000) return Math.floor(delta / 60_000) + " min ago";
  if (delta < 86_400_000) return Math.floor(delta / 3_600_000) + " h ago";
  if (delta < 7 * 86_400_000) return Math.floor(delta / 86_400_000) + " d ago";
  return fmtStamp(stamp, true);
}

function creatorSizeKey(value) {
  const text = String(value == null ? "" : value).trim().toLowerCase();
  if (text === "8192" || text === "8k") return "8k";
  if (text === "4096" || text === "4k") return "4k";
  return text;
}

function creatorButton(label, cls, onClick) {
  const button = el("button", cls, label);
  button.type = "button";
  button.onclick = onClick;
  return button;
}

function creatorBadge(text, kind) {
  return textEl("span", "badge " + (kind || ""), text);
}

function creatorField(label, control, hint) {
  const field = el("div", "field");
  const labelEl = textEl("label", "", label);
  if (control.id) labelEl.htmlFor = control.id;
  field.appendChild(labelEl);
  field.appendChild(control);
  if (hint) field.appendChild(textEl("div", "fieldhint", hint));
  return field;
}

function creatorInput(value, onCommit, options = {}) {
  const input = el("input");
  input.type = options.type || "text";
  input.value = value == null ? "" : String(value);
  if (options.min != null) input.min = String(options.min);
  if (options.max != null) input.max = String(options.max);
  if (options.step != null) input.step = String(options.step);
  if (options.placeholder) input.placeholder = options.placeholder;
  input.onchange = () => onCommit(input.value, input);
  input.addEventListener("keydown", event => {
    if (event.key === "Enter") {
      event.preventDefault();
      input.blur();
    }
  });
  return input;
}

function creatorSelect(options, value, onCommit) {
  const select = el("select");
  options.forEach(item => {
    const option = el("option", "", item.label);
    option.value = item.value;
    if (String(item.value) === String(value)) option.selected = true;
    select.appendChild(option);
  });
  select.onchange = () => onCommit(select.value);
  return select;
}

function creatorCheck(label, checked, onChange, disabled = false) {
  const wrapper = el("label", "creator-check");
  const input = el("input");
  input.type = "checkbox";
  input.checked = Boolean(checked);
  input.disabled = Boolean(disabled);
  input.onchange = () => onChange(input.checked);
  wrapper.appendChild(input);
  wrapper.appendChild(textEl("span", "", label));
  return wrapper;
}

function creatorProject() {
  return creatorState.data && creatorState.data.project ? creatorState.data.project : null;
}

function creatorAssets() {
  const data = creatorState.data;
  if (!data || !data.assets || !creatorState.variant) return {};
  return data.assets[creatorState.variant] || {};
}

function creatorVariant() {
  const project = creatorProject();
  if (!project || !creatorState.variant) return null;
  return project.variants[creatorState.variant] || null;
}

function creatorYaw() {
  if (creatorState.yaw != null) return creatorState.yaw;
  const variant = creatorVariant();
  return variant ? Number(variant.yaw) || 0 : 0;
}

function adoptCreatorState(data) {
  creatorState.data = data;
  creatorState.error = "";
  const names = data && data.active && data.project ? Object.keys(data.project.variants || {}) : [];
  if (!names.length) {
    creatorState.variant = "";
  } else if (!names.includes(creatorState.variant)) {
    creatorState.variant = names[0];
  }
  creatorState.yaw = null;
  if (!["panorama", "audio", "thumbnail"].includes(creatorState.preview)) {
    creatorState.preview = "panorama";
    creatorState.previewKey = "";
  }
}

async function refreshCreator() {
  try {
    adoptCreatorState(await jget("/api/project"));
  } catch (error) {
    creatorState.error = error.message || String(error);
  }
}

async function runCreatorAction(label, action) {
  if (creatorState.busy) return;
  creatorState.busy = label;
  renderCreator();
  try {
    await action();
  } catch (error) {
    showToast({ title: label + " failed", message: error.message || String(error), type: "error" });
  } finally {
    creatorState.busy = "";
    await refreshCreator();
    renderCreator();
  }
}

// ---------------------------------------------------------------- rendering

function captureCreatorScroll() {
  const pick = selector => document.querySelector(selector);
  return {
    left: pick(".creator-left")?.scrollTop || 0,
    center: pick(".creator-center")?.scrollTop || 0,
    preview: pick(".creator-preview")?.scrollTop || 0,
  };
}

function restoreCreatorScroll(scroll) {
  const apply = (selector, top) => {
    const node = document.querySelector(selector);
    if (node) node.scrollTop = top;
  };
  apply(".creator-left", scroll.left);
  apply(".creator-center", scroll.center);
  apply(".creator-preview", scroll.preview);
}

function renderCreator() {
  const host = document.getElementById("creator-view");
  if (!host) return;
  const scroll = captureCreatorScroll();
  host.innerHTML = "";

  if (creatorState.loading) {
    host.appendChild(
      renderCreatorMessageCard("", "Loading projects…"),
    );
  } else if (!creatorState.data) {
    host.appendChild(
      renderCreatorMessageCard(
        "Creator unavailable",
        creatorState.error || "The local server did not respond.",
        creatorButton("Retry", "toolbtn", () => bootCreator()),
      ),
    );
  } else if (!creatorState.data.active) {
    host.appendChild(renderCreatorWelcome());
  } else {
    host.appendChild(renderCreatorLayout());
  }
  restoreCreatorScroll(scroll);
  renderCreatorModal();
  mountCreatorPreview();
}

function renderCreatorMessageCard(title, message, action) {
  const card = el("section", "card results creator-shell creator-message");
  const header = el("div", "results-header");
  header.appendChild(el("h3", "results-title", "GXR Home Creator"));
  header.appendChild(
    el(
      "div",
      "results-note muted",
      "Build and preview Galaxy XR home environments.",
    ),
  );
  card.appendChild(header);
  if (title) card.appendChild(el("h2", "creator-message-title", title));
  card.appendChild(textEl("p", "muted", message));
  if (action) {
    const actions = el("div", "creator-welcome-actions");
    actions.appendChild(action);
    card.appendChild(actions);
  }
  return card;
}

function renderCreatorHeader(project) {
  const header = el("div", "results-header creator-shell-header");
  const title = el("div", "creator-shell-title");
  title.appendChild(el("h3", "results-title", "GXR Home Creator"));
  title.appendChild(el("div", "results-note muted", "Build and preview Galaxy XR home environments."));
  header.appendChild(title);

  const meta = el("div", "creator-shell-project");
  meta.appendChild(textEl("strong", "", project.name));
  meta.appendChild(textEl("span", "creator-shell-package", project.package));
  const names = Object.keys(project.variants || {});
  const summary = names.length
    ? names.length + " panorama" + (names.length === 1 ? "" : " variants")
    : "";
  if (summary) meta.appendChild(textEl("span", "creator-shell-summary", summary));
  header.appendChild(meta);

  const actions = el("div", "creator-shell-actions");
  if (project.auto) {
    const auto = creatorBadge("Auto", "good");
    auto.title = "Home switches between day and night at 05:00 and 18:00 local time.";
    actions.appendChild(auto);
  }
  const validation = creatorState.data.validation || {};
  actions.appendChild(
    creatorBadge(validation.ok ? "Ready" : "Needs work", validation.ok ? "good" : "bad"),
  );
  const build = creatorButton(
    creatorState.busy === "build" ? "Building…" : creatorBuildLabel(),
    "primary creator-primary",
    () => buildCreatorBundle(),
  );
  build.disabled = Boolean(creatorState.busy) || !validation.ok;
  build.title = "Builds all variants into one .gxrhome bundle.";
  actions.appendChild(build);
  actions.appendChild(creatorButton("Open exports", "toolbtn", () => openCreatorExports()));
  header.appendChild(actions);
  return header;
}

function renderCreatorWelcome() {
  const card = el("section", "card results creator-shell creator-welcome");
  const header = el("div", "results-header");
  header.appendChild(el("h3", "results-title", "GXR Home Creator"));
  header.appendChild(
    el(
      "div",
      "results-note muted",
      "Build signed Galaxy XR home environments from a 2:1 panorama, then import the bundle in GXR Manager.",
    ),
  );
  card.appendChild(header);

  const actions = el("div", "creator-welcome-actions");
  actions.appendChild(creatorButton("New home", "primary creator-primary", () => openNewProjectModal()));
  const first = creatorState.data.projects[0];
  if (first) {
    actions.appendChild(creatorButton("Open " + first.name, "toolbtn", () => openCreatorProject(first.slug)));
  }
  card.appendChild(actions);

  const recent = el("section", "creator-welcome-recent");
  const head = el("div", "creator-section-head");
  head.appendChild(el("h2", "", "Recent projects"));
  recent.appendChild(head);
  if (!creatorState.data.projects.length) {
    recent.appendChild(textEl("p", "muted", "No projects yet. Create one to get started."));
  } else {
    const list = el("div", "project-list");
    creatorState.data.projects.forEach(item => {
      list.appendChild(renderProjectRow(item));
    });
    recent.appendChild(list);
  }
  card.appendChild(recent);

  card.appendChild(
    textEl(
      "p",
      "creator-footnote muted",
      "Keys and exports live under homes/ next to the executable. Back up homes/keys to keep updating a home that is already applied.",
    ),
  );
  return card;
}

function renderCreatorLayout() {
  const shell = el("section", "card results creator-shell creator-editor-shell");
  shell.appendChild(renderCreatorHeader(creatorProject()));
  const layout = el("div", "creator-layout");
  layout.appendChild(renderCreatorSidebar());
  layout.appendChild(renderCreatorPreview());
  layout.appendChild(renderCreatorCenter());
  shell.appendChild(layout);
  return shell;
}

function renderProjectRow(item) {
  const row = el("div", "project-row");
  const button = el("button", "project-item" + (item.active ? " active" : ""));
  button.type = "button";
  button.appendChild(textEl("span", "project-item-name", item.name));
  button.appendChild(textEl("span", "project-item-meta", item.environment + " · " + creatorRelative(item.updated)));
  button.appendChild(textEl("span", "project-item-package", item.package));
  button.onclick = () => {
    if (!item.active) openCreatorProject(item.slug);
  };
  row.appendChild(button);
  const remove = creatorButton("×", "project-delete", () => confirmDeleteProject(item));
  remove.title = "Delete project";
  remove.setAttribute("aria-label", "Delete project " + item.name);
  row.appendChild(remove);
  return row;
}

function confirmDeleteProject(item) {
  confirmCreatorAction({
    title: 'Delete project "' + item.name + '"?',
    message:
      "This removes the project folder, uploaded assets and its local library copy under homes/library. Exported .gxrhome bundles are kept.",
    confirmLabel: "Delete project",
    danger: true,
    onConfirm: async () => {
      const wasActive = creatorState.data && creatorState.data.active === item.slug;
      const next = await jdel("/api/projects/" + encodeURIComponent(item.slug));
      if (wasActive) {
        creatorState.variant = "";
        creatorState.preview = "panorama";
        creatorState.previewKey = "";
      }
      adoptCreatorState(next);
      showToast({ title: "Project deleted", message: item.name, type: "success" });
    },
  });
}

function renderCreatorSidebar() {
  const aside = el("aside", "creator-left");
  const project = creatorProject();

  const projects = el("section", "creator-section");
  const projectHead = el("div", "creator-section-head");
  projectHead.appendChild(el("h2", "", "Projects"));
  projectHead.appendChild(creatorButton("+ New", "toolbtn creator-smallbtn", () => openNewProjectModal()));
  projects.appendChild(projectHead);

  const list = el("div", "project-list");
  (creatorState.data.projects || []).forEach(item => {
    list.appendChild(renderProjectRow(item));
  });
  projects.appendChild(list);
  if (project) {
    const actions = el("div", "creator-project-actions");
    actions.appendChild(
      creatorButton("Close project", "creator-linkbtn", () =>
        runCreatorAction("Close project", async () => {
          creatorState.variant = "";
          creatorState.preview = "panorama";
          await jpost("/api/projects/close", {});
        }),
      ),
    );
    actions.appendChild(
      creatorButton("Delete project", "creator-linkbtn creator-remove", () =>
        confirmDeleteProject({ slug: creatorState.data.active, name: project.name }),
      ),
    );
    projects.appendChild(actions);
  }
  aside.appendChild(projects);

  if (project) {
    const settings = el("section", "creator-section");
    const settingsHead = el("div", "creator-section-head");
    settingsHead.appendChild(el("h2", "", "Project settings"));
    settings.appendChild(settingsHead);

    const form = el("div", "creator-form recordgrid");
    form.appendChild(
      creatorField("Display name", creatorInput(project.name, value => saveProjectFields({ name: value }))),
    );
    form.appendChild(
      creatorField("Package", creatorInput(project.package, value => saveProjectFields({ package: value }))),
    );
    form.appendChild(
      creatorField(
        "Environment",
        creatorInput(project.environment, value => saveProjectFields({ environment: value })),
        "Used in the APK resource paths.",
      ),
    );

    const versionRow = el("div", "creator-form-row");
    versionRow.appendChild(
      creatorField(
        "Version code",
        creatorInput(project.versionCode, value => saveProjectFields({ versionCode: value }), {
          type: "number",
          min: 1,
          step: 1,
        }),
      ),
    );
    versionRow.appendChild(
      creatorField(
        "Version name",
        creatorInput(project.versionName, value => saveProjectFields({ versionName: value })),
      ),
    );
    form.appendChild(versionRow);

    form.appendChild(
      creatorField(
        "Texture size",
        creatorSelect(
          [
            { value: "4k", label: "4K — 4096px" },
            { value: "8k", label: "8K — 8192px" },
          ],
          creatorSizeKey(project.size),
          value => saveProjectFields({ size: value }),
        ),
        "8192 is the maximum width Home can load.",
      ),
    );
    form.appendChild(
      creatorField(
        "JPEG quality",
        creatorInput(project.quality, value => saveProjectFields({ quality: value }), {
          type: "number",
          min: 90,
          max: 100,
          step: 1,
        }),
        "98 with 4:4:4 is the creator default.",
      ),
    );
    form.appendChild(
      textEl(
        "div",
        "fieldhint",
        "Panoramas are unlit. Home still requires a tiny black IBL placeholder; custom IBL is not part of this creator.",
      ),
    );

    const variantNames = Object.keys(project.variants || {});
    const canAuto = variantNames.includes("day") && variantNames.includes("night");
    const autoOn = project.auto === true;
    const autoField = el("div", "field creator-auto-field");
    autoField.appendChild(
      creatorCheck(
        "Auto day/night theme",
        autoOn,
        value => saveProjectFields({ auto: value }),
        !canAuto && !autoOn,
      ),
    );
    autoField.appendChild(
      textEl(
        "div",
        "fieldhint",
        canAuto
          ? "Home switches between day and night at 05:00 and 18:00 local time."
          : autoOn
            ? "Auto is on, but day and night panorama variants are required."
            : "Requires panorama variants named day and night.",
      ),
    );
    form.appendChild(autoField);
    settings.appendChild(form);
    aside.appendChild(settings);
  }

  return aside;
}

function renderCreatorCenter() {
  const center = el("section", "creator-center");
  const project = creatorProject();
  const names = Object.keys(project.variants || {});

  const head = el("div", "creator-section-head");
  head.appendChild(el("h2", "", "Variants"));
  head.appendChild(creatorButton("+ Add variant", "toolbtn creator-smallbtn", () => openAddVariantModal()));
  center.appendChild(head);

  if (project.auto) {
    const autoNote = el("div", "creator-auto-note");
    autoNote.appendChild(creatorBadge("Auto", "good"));
    autoNote.appendChild(textEl("span", "", "Day 05:00–17:59 · Night 18:00–04:59 local time"));
    center.appendChild(autoNote);
  }

  if (!names.length) {
    const empty = el("div", "creator-empty");
    empty.appendChild(textEl("div", "creator-empty-title", "No variants yet"));
    empty.appendChild(
      textEl(
        "p",
        "muted",
        "Add a variant such as day or night, then drop a 2:1 panorama into it.",
      ),
    );
    empty.appendChild(creatorButton("Add the first variant", "toolbtn", () => openAddVariantModal()));
    center.appendChild(empty);
    center.appendChild(renderCreatorValidation());
    return center;
  }

  const tabs = el("div", "variant-tabs");
  names.forEach(name => {
    const tab = el("button", "variant-tab" + (name === creatorState.variant ? " active" : ""));
    tab.type = "button";
    tab.appendChild(textEl("span", "variant-tab-name", name));
    tab.appendChild(textEl("span", "variant-tab-kind", "panorama"));
    tab.onclick = () => selectCreatorVariant(name);
    tabs.appendChild(tab);
  });
  center.appendChild(tabs);

  center.appendChild(renderVariantEditor());
  center.appendChild(renderCreatorValidation());
  return center;
}

function selectCreatorVariant(name) {
  if (creatorState.variant === name) return;
  creatorState.variant = name;
  creatorState.yaw = null;
  if (!["panorama", "audio", "thumbnail"].includes(creatorState.preview)) {
    creatorState.preview = "panorama";
  }
  creatorState.previewKey = "";
  renderCreator();
}

function renderVariantEditor() {
  const name = creatorState.variant;
  const assets = creatorAssets();
  const sourceInfo = assets.panorama;
  const wrap = el("section", "creator-variant-editor");

  const head = el("div", "creator-variant-head");
  const title = el("div", "creator-variant-title");
  title.appendChild(el("h3", "", name));
  title.appendChild(creatorBadge("Panorama", "good"));
  if (!sourceInfo) title.appendChild(creatorBadge("No source", ""));
  head.appendChild(title);

  const actions = el("div", "creator-variant-actions");
  actions.appendChild(
    creatorButton("Delete variant", "toolbtn danger creator-smallbtn", () =>
      confirmCreatorAction({
        title: 'Delete variant "' + name + '"?',
        message: "Its uploaded assets will be removed from this project.",
        confirmLabel: "Delete variant",
        danger: true,
        onConfirm: async () => {
          const next = await jdel("/api/project/variants/" + encodeURIComponent(name));
          if (creatorState.variant === name) creatorState.variant = "";
          adoptCreatorState(next);
        },
      }),
    ),
  );
  head.appendChild(actions);
  wrap.appendChild(head);

  wrap.appendChild(
    textEl(
      "div",
      "fieldhint creator-kind-hint",
      "Panorama variant: 2:1 equirectangular photo, shown as an unlit sphere.",
    ),
  );

  const sourceGrid = el("div", "asset-grid creator-source-grid");
  sourceGrid.appendChild(renderAssetCard("panorama", sourceInfo));
  wrap.appendChild(sourceGrid);

  const grid = el("div", "asset-grid creator-secondary-grid");
  grid.appendChild(renderAssetCard("thumbnail", assets.thumbnail));
  grid.appendChild(renderAssetCard("ambient", assets.ambient));
  wrap.appendChild(grid);

  const controls = el("div", "creator-variant-controls");
  if (assets.panorama) {
    const row = el("div", "creator-control");
    const label = el("div", "creator-control-label");
    label.appendChild(textEl("span", "", "Forward view"));
    const value = textEl("span", "creator-control-value", Math.round(creatorYaw()) + "°");
    label.appendChild(value);
    row.appendChild(label);
    const slider = el("input", "creator-slider");
    slider.type = "range";
    slider.min = "0";
    slider.max = "360";
    slider.step = "1";
    slider.value = String(Math.round(creatorYaw()));
    const applyYaw = () => {
      creatorState.yaw = Number(slider.value);
      value.textContent = slider.value + "°";
      const viewer = window.GXRCreatorPreview;
      if (viewer && creatorState.preview === "panorama") {
        viewer.setPanoramaYaw(creatorState.yaw);
        viewer.resetPanoramaView();
      }
    };
    slider.oninput = applyYaw;
    slider.onpointerdown = applyYaw;
    slider.onchange = () => saveVariantFields(name, { yaw: Number(slider.value) });
    row.appendChild(slider);
    row.appendChild(
      textEl(
        "div",
        "fieldhint",
        "Sets which part of the panorama faces forward when the home opens.",
      ),
    );
    controls.appendChild(row);
  }

  if (controls.childElementCount) wrap.appendChild(controls);
  return wrap;
}

function renderAssetCard(kind, info) {
  const config = CREATOR_KINDS[kind];
  const source = kind === "panorama";
  const card = el("article", "asset-card" + (config.wide ? " asset-card-wide" : "") + (source ? " asset-card-source" : ""));
  const head = el("div", "asset-card-head");
  head.appendChild(textEl("div", "asset-card-title", config.title));
  if (info) {
    const actions = el("div", "asset-card-actions");
    actions.appendChild(renderAssetReplace(kind));
    if (!(kind === "thumbnail" && info.generated)) {
      actions.appendChild(
        creatorButton("Remove", "creator-linkbtn creator-remove", () =>
          confirmCreatorAction({
            title: "Remove " + config.label.toLowerCase() + "?",
            message: (info.filename || config.label) + " will be removed from this variant.",
            confirmLabel: "Remove",
            danger: true,
            onConfirm: async () => {
              const variantName = creatorState.variant;
              adoptCreatorState(
                await jdel(
                  "/api/project/asset?variant=" +
                    encodeURIComponent(variantName) +
                    "&kind=" +
                    kind,
                ),
              );
            },
          }),
        ),
      );
    }
    head.appendChild(actions);
  }
  card.appendChild(head);
  if (info && kind === "thumbnail" && info.generated) {
    card.appendChild(textEl("div", "fieldhint", "A panorama generates this automatically."));
  }

  if (info) {
    if (kind === "panorama" && info.preview_url) {
      const thumb = el("img", "asset-thumb");
      thumb.src = info.preview_url;
      thumb.alt = "";
      thumb.loading = "lazy";
      card.appendChild(thumb);
    } else if (kind === "thumbnail" && info.url) {
      const thumb = el("img", "asset-thumb");
      thumb.src = info.url;
      thumb.alt = "";
      thumb.loading = "lazy";
      card.appendChild(thumb);
    }
    card.appendChild(textEl("div", "asset-name", info.filename || "Generated from the panorama"));
    const meta = el("div", "asset-meta");
    if (kind === "panorama") {
      meta.appendChild(textEl("span", "", info.width + " × " + info.height));
      meta.appendChild(textEl("span", "", creatorBytes(info.size)));
      meta.appendChild(textEl("span", "", "2:1 equirectangular"));
    } else if (kind === "thumbnail") {
      if (info.generated) {
        meta.appendChild(textEl("span", "", "Auto-generated"));
      } else {
        meta.appendChild(textEl("span", "", info.width + " × " + info.height));
        meta.appendChild(textEl("span", "", creatorBytes(info.size)));
      }
    } else if (kind === "ambient") {
      meta.appendChild(textEl("span", "", info.codec));
      meta.appendChild(textEl("span", "", Math.round(info.sample_rate / 1000) + " kHz"));
      meta.appendChild(textEl("span", "", info.channels + " ch"));
      meta.appendChild(textEl("span", "", info.duration.toFixed(1) + " s"));
      meta.appendChild(textEl("span", "", creatorBytes(info.size)));
    }
    card.appendChild(meta);
    if (kind === "ambient") {
      if (info.channels !== 4) {
        card.appendChild(
          textEl(
            "div",
            "fieldhint",
            info.channels +
              "-channel audio is converted to 4-channel first-order ambisonics during build; Home expects 4 channels.",
          ),
        );
      }
    }
  } else {
    card.appendChild(renderAssetDrop(kind));
  }
  return card;
}

function renderAssetReplace(kind) {
  const config = CREATOR_KINDS[kind];
  const wrap = el("span", "asset-replace");
  const input = el("input");
  input.type = "file";
  input.accept = config.accept;
  input.hidden = true;
  const button = creatorButton("Replace", "creator-linkbtn", () => input.click());
  input.onchange = () => {
    const file = input.files && input.files[0];
    if (file) uploadCreatorAsset(creatorState.variant, kind, file);
  };
  wrap.appendChild(button);
  wrap.appendChild(input);
  return wrap;
}

function renderAssetDrop(kind) {
  const config = CREATOR_KINDS[kind];
  const drop = el("div", "asset-drop");
  drop.tabIndex = 0;
  drop.setAttribute("role", "button");
  drop.setAttribute("aria-label", "Add " + config.title);
  drop.appendChild(textEl("div", "asset-drop-title", config.title));
  drop.appendChild(textEl("div", "asset-drop-hint", "Drop " + config.noun + " or"));
  const input = el("input");
  input.type = "file";
  input.accept = config.accept;
  input.hidden = true;
  const choose = creatorButton("Choose file", "toolbtn creator-choose", () => input.click());
  drop.appendChild(choose);
  drop.appendChild(textEl("div", "asset-drop-hint", config.hint));

  const pick = () => input.click();
  drop.onclick = pick;
  drop.onkeydown = event => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      pick();
    }
  };
  choose.onclick = event => {
    event.stopPropagation();
    pick();
  };
  input.onchange = () => {
    const file = input.files && input.files[0];
    if (file) uploadCreatorAsset(creatorState.variant, kind, file);
  };
  drop.addEventListener("dragover", event => {
    event.preventDefault();
    drop.classList.add("dragging");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("dragging"));
  drop.addEventListener("drop", event => {
    event.preventDefault();
    event.stopPropagation();
    drop.classList.remove("dragging");
    const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
    if (file) uploadCreatorAsset(creatorState.variant, kind, file);
  });
  drop.appendChild(input);
  return drop;
}

function renderCreatorValidation() {
  const validation = creatorState.data.validation || { ok: false, errors: [], warnings: [] };
  const card = el("section", "creator-validation");
  const head = el("div", "creator-section-head");
  head.appendChild(el("h2", "", "Build check"));
  head.appendChild(creatorBadge(validation.ok ? "Ready" : "Not ready", validation.ok ? "good" : "bad"));
  card.appendChild(head);

  if (validation.ok) {
    card.appendChild(textEl("p", "creator-validation-ok", "Everything Home needs is present."));
  } else {
    (validation.errors || []).forEach(message => {
      const line = el("div", "creator-validation-line creator-validation-error");
      line.appendChild(textEl("span", "creator-validation-mark", "!"));
      line.appendChild(textEl("span", "", message));
      card.appendChild(line);
    });
  }
  (validation.warnings || []).forEach(message => {
    const line = el("div", "creator-validation-line creator-validation-warning");
    line.appendChild(textEl("span", "creator-validation-mark", "!"));
    line.appendChild(textEl("span", "", message));
    card.appendChild(line);
  });

  const project = creatorProject();
  const names = Object.keys((project && project.variants) || {});
  if (names.length) {
    card.appendChild(
      textEl(
        "div",
        "creator-build-summary",
        "Bundle: " + names.length + " panorama variant" + (names.length === 1 ? "" : "s"),
      ),
    );
  }

  const build = creatorState.data.build;
  if (build) {
    const box = el("div", "creator-lastbuild");
    box.appendChild(
      textEl(
        "div",
        "creator-lastbuild-title",
        "Last build · " + creatorBytes(build.size) + " · " + creatorRelative(build.at),
      ),
    );
    box.appendChild(textEl("div", "creator-lastbuild-path", build.path));
    const actions = el("div", "creator-lastbuild-actions");
    actions.appendChild(
      creatorButton("Build again", "toolbtn", () => buildCreatorBundle()),
    );
    actions.appendChild(
      creatorButton("Reveal exports", "creator-linkbtn", () => openCreatorExports()),
    );
    box.appendChild(actions);
    card.appendChild(box);
  }

  const actions = el("div", "creator-build-actions");
  const buildButton = creatorButton(
    creatorState.busy === "build" ? "Building…" : creatorBuildLabel(),
    "primary creator-primary",
    () => buildCreatorBundle(),
  );
  buildButton.disabled = Boolean(creatorState.busy) || !validation.ok;
  buildButton.title = "Builds all variants into one .gxrhome bundle.";
  actions.appendChild(buildButton);
  actions.appendChild(
    textEl(
      "span",
      "fieldhint",
      validation.ok ? "Writes " + projectOutputName() + " to homes/exports." : "Fix the errors above to build.",
    ),
  );
  card.appendChild(actions);
  return card;
}

function projectOutputName() {
  const project = creatorProject();
  return project ? project.environment + ".gxrhome" : "the bundle";
}

function creatorBuildLabel() {
  return "Build panorama .gxrhome";
}

function renderCreatorPreview() {
  const aside = el("aside", "creator-preview");
  const head = el("div", "creator-section-head creator-preview-head");
  head.appendChild(el("h2", "", "Preview"));
  aside.appendChild(head);

  const assets = creatorAssets();
  if (!CREATOR_PREVIEW_TABS.some(item => item.id === creatorState.preview)) {
    creatorState.preview = "panorama";
  }
  const tabs = el("div", "preview-tabs");
  CREATOR_PREVIEW_TABS.forEach(item => {
    const available = Boolean(assets[item.asset]);
    const tab = el(
      "button",
      "preview-tab" +
        (creatorState.preview === item.id ? " active" : "") +
        (available ? "" : " empty"),
    );
    tab.type = "button";
    tab.appendChild(textEl("span", "", item.label));
    if (!available) tab.appendChild(textEl("span", "preview-tab-dot", "·"));
    tab.onclick = () => {
      creatorState.preview = item.id;
      creatorState.previewKey = "";
      renderCreator();
    };
    tabs.appendChild(tab);
  });
  aside.appendChild(tabs);

  const stage = el("div", "preview-stage");
  stage.id = "creator-preview-stage";
  aside.appendChild(stage);

  const meta = el("div", "preview-meta");
  const kind = creatorState.preview;
  const info = assets[kind === "audio" ? "ambient" : kind];
  if (info) {
    const chips = el("div", "preview-chips");
    const add = text => chips.appendChild(textEl("span", "preview-chip", text));
    if (kind === "panorama") {
      add(info.width + " × " + info.height);
      add(creatorBytes(info.size));
      add("Yaw " + Math.round(creatorYaw()) + "°");
    } else if (kind === "audio") {
      add(info.codec);
      add(Math.round(info.sample_rate / 1000) + " kHz");
      add(info.channels + " ch");
      add(info.duration.toFixed(1) + " s");
    } else if (kind === "thumbnail") {
      if (info.generated) {
        add("Generated from panorama");
      } else {
        add(info.width + " × " + info.height);
        add(creatorBytes(info.size));
      }
    }
    meta.appendChild(chips);
  }
  const note = el("p", "preview-note");
  meta.appendChild(note);
  aside.appendChild(meta);
  return aside;
}

// ------------------------------------------------------------------ previews

function previewMessage(stage, title, body) {
  const message = el("div", "preview-message");
  message.appendChild(textEl("div", "preview-message-title", title));
  if (body) message.appendChild(textEl("div", "", body));
  stage.appendChild(message);
}

function previewHint(stage, text) {
  stage.appendChild(textEl("div", "preview-hint", text));
}

async function mountCreatorPreview() {
  const stage = document.getElementById("creator-preview-stage");
  const seq = ++creatorState.previewSeq;
  const viewer = window.GXRCreatorPreview;
  const assets = creatorAssets();
  const tab = creatorState.preview;
  const note = document.querySelector(".preview-note");
  const setNote = text => {
    if (note) note.textContent = text || "";
  };

  if (!stage) {
    if (viewer) {
      viewer.stop();
      viewer.detach();
    }
    creatorState.previewKey = "";
    return;
  }

  if (!creatorState.data || !creatorState.data.active) {
    if (viewer) {
      viewer.stop();
      viewer.detach();
    }
    creatorState.previewKey = "";
    return;
  }

  if (!creatorState.variant) {
    if (viewer) {
      viewer.stop();
      viewer.detach();
    }
    creatorState.previewKey = "";
    previewMessage(
      stage,
      "Nothing to preview yet",
      "Add a variant, then drop a 2:1 panorama into it.",
    );
    setNote("Preview opens automatically once a source asset is added.");
    return;
  }

  if (tab === "audio") {
    if (viewer) {
      viewer.stop();
      viewer.detach();
    }
    if (assets.ambient) {
      renderAudioPreview(stage, assets.ambient);
      setNote("Play the ambient loop. Home receives it as 4-channel first-order ambisonics.");
    } else {
      previewMessage(stage, "No ambient sound", "Drop an OGG Vorbis or Opus file in the editor.");
    }
    return;
  }

  if (tab === "thumbnail") {
    if (viewer) {
      viewer.stop();
      viewer.detach();
    }
    if (assets.thumbnail) {
      renderThumbnailPreview(stage, assets.thumbnail);
      setNote(
        assets.thumbnail.generated
          ? "Generated from the panorama when no custom thumbnail is set."
          : "Used as the picker card image.",
      );
    } else {
      previewMessage(stage, "No thumbnail", "A panorama generates one automatically.");
    }
    return;
  }

  const ready = window.GXRCreatorPreview || (await creatorPreviewReady);
  if (seq !== creatorState.previewSeq || !document.body.contains(stage)) return;

  if (!ready || !ready.attach(stage)) {
    previewMessage(stage, "3D preview unavailable", "This webview could not create a WebGL context.");
    return;
  }

  const yaw = creatorYaw();
  const key = assets.panorama ? "pano|" + creatorState.variant + "|" + assets.panorama.asset_url : "";

  if (!key) {
    ready.stop();
    ready.detach();
    creatorState.previewKey = "";
    previewMessage(stage, "No panorama", "Drop a 2:1 panorama into this variant.");
    setNote("");
    return;
  }

  try {
    if (key !== creatorState.previewKey) {
      const shown = await ready.showPanorama(assets.panorama.asset_url, yaw);
      if (seq !== creatorState.previewSeq) return;
      if (!shown) return;
      creatorState.previewKey = key;
      ready.setPanoramaYaw(creatorYaw());
    } else {
      ready.attach(stage);
      ready.setPanoramaYaw(yaw);
    }
    previewHint(stage, "Drag to look around");
    setNote("Interactive equirectangular view. The yaw slider sets the forward direction and snaps the camera back to it.");
  } catch (error) {
    ready.stop();
    previewMessage(stage, "Preview failed", error.message || String(error));
    setNote("");
  }
}

function renderAudioPreview(stage, info) {
  const wrap = el("div", "audio-preview");
  const canvas = el("canvas", "preview-waveform");
  wrap.appendChild(canvas);
  const audio = el("audio");
  audio.controls = true;
  audio.preload = "metadata";
  audio.src = info.url;
  wrap.appendChild(audio);
  const meta = el("div", "preview-chips");
  [
    info.codec,
    Math.round(info.sample_rate / 1000) + " kHz",
    info.channels + " ch",
    info.duration.toFixed(1) + " s",
    creatorBytes(info.size),
  ].forEach(value => meta.appendChild(textEl("span", "preview-chip", value)));
  wrap.appendChild(meta);
  stage.appendChild(wrap);

  const draw = peaks => {
    const width = Math.max(1, canvas.clientWidth);
    const height = Math.max(1, canvas.clientHeight);
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    const context = canvas.getContext("2d");
    if (!context) return;
    context.scale(ratio, ratio);
    context.clearRect(0, 0, width, height);
    context.fillStyle = "#0a0f15";
    context.fillRect(0, 0, width, height);
    context.strokeStyle = "#2b3a4a";
    context.beginPath();
    context.moveTo(0, height / 2);
    context.lineTo(width, height / 2);
    context.stroke();
    if (!peaks || !peaks.length) return;
    const barWidth = Math.max(1, width / peaks.length);
    context.fillStyle = "#4f9dff";
    peaks.forEach((peak, index) => {
      const barHeight = Math.max(1, peak * (height - 8));
      context.fillRect(index * barWidth, (height - barHeight) / 2, Math.max(1, barWidth - 1), barHeight);
    });
  };

  const decode = async () => {
    try {
      const url =
        info.waveform_url ||
        "/api/preview/waveform?variant=" + encodeURIComponent(creatorState.variant);
      const response = await fetch(url);
      if (!response.ok) throw new Error(await creatorApiError(response));
      const data = await response.json();
      requestAnimationFrame(() => draw(data.peaks || []));
    } catch (error) {
      draw([]);
      wrap.appendChild(textEl("div", "fieldhint", "Waveform unavailable: " + (error.message || error)));
    }
  };
  requestAnimationFrame(() => draw([]));
  decode();
}

function renderThumbnailPreview(stage, info) {
  const wrap = el("div", "thumb-preview");
  const card = el("div", "thumb-card");
  const image = el("img");
  image.src = info.url;
  image.alt = "Picker thumbnail";
  card.appendChild(image);
  const label = el("div", "thumb-card-label");
  label.appendChild(textEl("strong", "", creatorProject()?.name || "Home"));
  label.appendChild(textEl("span", "", creatorState.variant || ""));
  card.appendChild(label);
  wrap.appendChild(card);
  stage.appendChild(wrap);
}

// ------------------------------------------------------------------- actions

async function saveProjectFields(patch) {
  try {
    adoptCreatorState(await jpost("/api/project/fields", patch));
    renderCreator();
  } catch (error) {
    showToast({ title: "Could not save project", message: error.message || String(error), type: "error" });
    await refreshCreator();
    renderCreator();
  }
}

async function saveVariantFields(name, patch) {
  try {
    adoptCreatorState(await jpost("/api/project/variants/" + encodeURIComponent(name), patch));
    creatorState.yaw = null;
    renderCreator();
  } catch (error) {
    showToast({ title: "Could not save variant", message: error.message || String(error), type: "error" });
    creatorState.yaw = null;
    await refreshCreator();
    renderCreator();
  }
}

async function uploadCreatorAsset(variant, kind, file) {
  const config = CREATOR_KINDS[kind];
  const extension = "." + (file.name.split(".").pop() || "").toLowerCase();
  if (!config.extensions.includes(extension)) {
    showToast({
      title: "Unsupported file",
      message: config.title + " needs " + config.extensions.join(", "),
      type: "error",
    });
    return;
  }
  const toastId = showToast({
    title: "Adding " + config.label.toLowerCase(),
    message: file.name + " · " + creatorBytes(file.size),
    type: "info",
    persistent: true,
  });
  try {
    const response = await fetch(
      "/api/project/asset?variant=" +
        encodeURIComponent(variant) +
        "&kind=" +
        kind +
        "&filename=" +
        encodeURIComponent(file.name),
      {
        method: "POST",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-GXR-Profiler-Token": API_TOKEN,
        },
        body: file,
      },
    );
    if (!response.ok) throw new Error(await creatorApiError(response));
    dismissToast(toastId);
    adoptCreatorState(await response.json());
    if (kind === "panorama") creatorState.preview = "panorama";
    creatorState.previewKey = "";
    showToast({
      title: "Added " + config.label.toLowerCase(),
      message: file.name,
      type: "success",
    });
    renderCreator();
  } catch (error) {
    dismissToast(toastId);
    showToast({
      title: "Upload failed",
      message: error.message || String(error),
      type: "error",
    });
  }
}

function openCreatorProject(slug) {
  runCreatorAction("Open project", async () => {
    creatorState.variant = "";
    creatorState.preview = "panorama";
    creatorState.previewKey = "";
    adoptCreatorState(await jpost("/api/projects/open", { slug }));
  });
}

async function buildCreatorBundle() {
  if (creatorState.busy) return;
  creatorState.busy = "build";
  renderCreator();
  const toastId = showToast({
    title: "Building .gxrhome",
    message: "Resizing the texture, signing the APK and assembling the bundle. 8K builds can take a while.",
    type: "info",
    persistent: true,
  });
  try {
    const result = await jpost("/api/project/build", {});
    dismissToast(toastId);
    showToast({
      title: "Bundle built",
      message: result.path + "\n" + creatorBytes(result.size),
      type: "success",
      duration: 15000,
    });
  } catch (error) {
    dismissToast(toastId);
    showToast({
      title: "Build failed",
      message: error.message || String(error),
      type: "error",
    });
  } finally {
    creatorState.busy = "";
    await refreshCreator();
    renderCreator();
  }
}

async function openCreatorExports() {
  try {
    const result = await jpost("/api/project/open-output", {});
    showToast({ title: "Opened exports", message: result.path, type: "success" });
  } catch (error) {
    showToast({ title: "Could not open exports", message: error.message || String(error), type: "error" });
  }
}

// -------------------------------------------------------------------- modals

function renderCreatorModal() {
  const existing = document.getElementById("creator-modal");
  if (existing) existing.remove();
  const modal = creatorState.modal;
  if (!modal) return;

  const backdrop = el("div", "creator-modal-backdrop");
  backdrop.id = "creator-modal";
  backdrop.addEventListener("mousedown", event => {
    if (event.target === backdrop && !modal.busy) closeCreatorModal();
  });

  const card = el("div", "creator-modal");
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-modal", "true");
  const head = el("div", "creator-modal-head");
  head.appendChild(el("h3", "", modal.title));
  const close = creatorButton("×", "creator-modal-close", () => closeCreatorModal());
  close.setAttribute("aria-label", "Close");
  head.appendChild(close);
  card.appendChild(head);

  if (modal.message) {
    card.appendChild(textEl("p", "creator-modal-message", modal.message));
  }
  if (modal.description) {
    card.appendChild(textEl("p", "creator-modal-message muted", modal.description));
  }

  const fields = modal.fields || [];
  const fieldGrid = el("div", "recordgrid");
  fields.forEach(field => {
    const value = modal.values?.[field.key] ?? field.value ?? "";
    let input;
    if (Array.isArray(field.options)) {
      input = creatorSelect(field.options, value, () => {});
      input.id = "creator-modal-" + field.key;
      input.dataset.key = field.key;
      input.onchange = () => {
        modal.values = modal.values || {};
        modal.values[field.key] = input.value;
      };
    } else {
      input = creatorInput(value, () => {}, { placeholder: field.placeholder });
      input.id = "creator-modal-" + field.key;
      input.dataset.key = field.key;
      input.oninput = () => {
        modal.values = modal.values || {};
        modal.values[field.key] = input.value;
      };
    }
    fieldGrid.appendChild(creatorField(field.label, input, field.hint));
  });
  if (fields.length) card.appendChild(fieldGrid);

  if (modal.preview) {
    card.appendChild(modal.preview());
  }

  const actions = el("div", "creator-modal-actions");
  actions.appendChild(
    creatorButton("Cancel", "toolbtn", () => closeCreatorModal()),
  );
  const confirm = creatorButton(
    modal.busy ? "Working…" : modal.confirmLabel || "Continue",
    "primary creator-primary" + (modal.danger ? " danger" : ""),
    () => submitCreatorModal(fields),
  );
  confirm.disabled = Boolean(modal.busy);
  actions.appendChild(confirm);
  card.appendChild(actions);

  backdrop.appendChild(card);
  document.body.appendChild(backdrop);
  if (!modal.busy) {
    const first = card.querySelector("input");
    if (first) {
      first.focus();
      first.select();
    }
  }
}

async function submitCreatorModal(fields) {
  const modal = creatorState.modal;
  if (!modal || modal.busy) return;
  const values = {};
  fields.forEach(field => {
    const input = document.getElementById("creator-modal-" + field.key);
    values[field.key] = input ? input.value.trim() : "";
  });
  modal.values = values;
  modal.busy = true;
  renderCreatorModal();
  try {
    await modal.onConfirm(values);
    creatorState.modal = null;
    renderCreator();
  } catch (error) {
    modal.busy = false;
    renderCreatorModal();
    showToast({ title: "Action failed", message: error.message || String(error), type: "error" });
  }
}

function closeCreatorModal() {
  const modal = creatorState.modal;
  if (!modal || modal.busy) return;
  creatorState.modal = null;
  renderCreatorModal();
}

function openNewProjectModal() {
  creatorState.modal = {
    title: "New home",
    description: "A project holds one environment with one or more variants such as day and night.",
    fields: [
      { key: "name", label: "Display name", value: "", placeholder: "My new home" },
    ],
    confirmLabel: "Create home",
    busy: false,
    values: {},
    onConfirm: async values => {
      const name = (values.name || "").trim();
      if (!name) throw new Error("Enter a display name");
      const next = await jpost("/api/projects/new", { name });
      adoptCreatorState(next);
      creatorState.variant = "";
      creatorState.preview = "panorama";
      creatorState.previewKey = "";
      if (next.projects && next.projects.length) {
        showToast({ title: "Home created", message: name, type: "success" });
      }
    },
  };
  renderCreatorModal();
}

function openAddVariantModal() {
  const project = creatorProject();
  if (!project) return;
  const names = Object.keys(project.variants || {});
  const suggestion = names.length ? "" : "day";
  creatorState.modal = {
    title: "Add variant",
    description: "Variants appear as day/night themes in the headset picker.",
    fields: [
      {
        key: "name",
        label: "Variant name",
        value: suggestion,
        placeholder: "night",
        hint: "2-32 lowercase letters, digits or underscores.",
      },
    ],
    confirmLabel: "Add variant",
    busy: false,
    values: {},
    onConfirm: async values => {
      const name = (values.name || "").trim().toLowerCase();
      if (!name) throw new Error("Enter a variant name");
      const next = await jpost("/api/project/variants", { name });
      adoptCreatorState(next);
      creatorState.variant = name;
      creatorState.yaw = null;
      creatorState.preview = "panorama";
      creatorState.previewKey = "";
    },
  };
  renderCreatorModal();
}

function confirmCreatorAction({ title, message, confirmLabel, danger, onConfirm }) {
  creatorState.modal = {
    title,
    message,
    confirmLabel: confirmLabel || "Continue",
    danger: Boolean(danger),
    busy: false,
    values: {},
    onConfirm,
  };
  renderCreatorModal();
}

// ---------------------------------------------------------------------- boot

async function bootCreator() {
  creatorState.loading = true;
  creatorState.error = "";
  renderCreator();
  try {
    const [schema, state] = await Promise.all([
      jget("/api/schema").catch(() => null),
      jget("/api/project"),
    ]);
    applyCreatorSchema(schema);
    adoptCreatorState(state);
  } catch (error) {
    creatorState.error = error.message || String(error);
  }
  creatorState.loading = false;
  renderCreator();
}

document.addEventListener("keydown", event => {
  if (event.key === "Escape" && creatorState.modal && !creatorState.modal.busy) {
    closeCreatorModal();
  }
});

bootCreator();
