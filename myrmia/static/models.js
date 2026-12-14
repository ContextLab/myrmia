// Installed models and downloadable variants have different sources and actions.
export const searchPanel = `
<section class="inset" id="catalog">
 <label for="model-query" id="catalog-title"></label>
 <div class="model-query"><input id="model-query" type="search" maxlength="120" autocomplete="off" placeholder="Model family or size"><button type="button" id="search-models">Search</button></div>
 <p id="capacity"></p>
 <p role="status" id="progress"></p>
 <div id="matches" hidden>
  <label>Discovered models<select id="available"></select></label>
  <div class="row"><strong id="estimate"></strong><button type="button" id="install">Download model</button></div>
  <small>Estimated fit with room for context. Actual memory use varies by runtime and prompt.</small>
 </div>
</section>`;

function capacity(info) {
  const gib = (n) => Math.floor(n / 1024 ** 3) + " GiB";
  const same = info.gpus.every((g) => g.name === info.gpus[0].name);
  const gpu = info.gpus.length
    ? `${info.gpus.length} ${same ? "× " + info.gpus[0].name : "GPUs"} · ${gib(info.gpus.reduce((sum, g) => sum + g.free, 0))} free VRAM · `
    : "";
  return (
    gpu + gib(info.ram) + " available RAM · " + gib(info.disk) + " free disk"
  );
}

export function modelSearch(modal, api) {
  const find = (selector) => modal.querySelector(selector);
  const panel = find("#catalog"),
    field = find("#model-query"),
    search = find("#search-models"),
    list = find("#available"),
    install = find("#install"),
    matches = find("#matches"),
    status = find("#progress"),
    stats = find("#capacity"),
    endpoint = find("[name=endpoint]"),
    runtime = find("#service") || find("[name=provider]"),
    submit = find("[type=submit]");
  let generation = 0,
    timer,
    results;
  const current = (id) => id === generation && panel.isConnected && modal.open;
  const target = () => ({
    service: runtime.value,
    endpoint: endpoint.dataset.setup || endpoint.value.trim(),
  });
  const invalidate = () => {
    clearTimeout(timer);
    generation++;
    list.replaceChildren();
    matches.hidden = true;
    stats.textContent = status.textContent = "";
  };
  const reset = () => {
    invalidate();
    field.value = "";
    panel.hidden = runtime.value === "hf-endpoint";
    const remote = runtime.value === "ssh";
    find("#catalog-title").textContent = remote
      ? "Set up a model on this server"
      : "Find models to download";
    status.textContent = remote
      ? "Search Ollama for models that fit the remote machine. Only the search text goes to the public registry."
      : "Search " +
        (runtime.value === "1234"
          ? "Hugging Face GGUF files"
          : "Ollama’s library") +
        " for models that fit this computer.";
  };
  const showSelection = () => {
    const item = results[list.selectedIndex];
    find("#estimate").textContent = item.installed
      ? "Installed"
      : "Download · " + item.size + " GB";
    install.textContent =
      runtime.value !== "ssh"
        ? "Download model"
        : item.installed
          ? "Test & use"
          : "Set up & test";
  };
  list.onchange = showSelection;
  async function run() {
    if (!panel.isConnected || !modal.open) return;
    invalidate();
    const id = generation,
      request = target();
    find(".error").textContent = "";
    if (!request.endpoint) {
      status.textContent = "Enter a server address first.";
      return;
    }
    status.textContent =
      request.service === "ssh"
        ? "Checking server and searching Ollama…"
        : "Checking this computer and searching…";
    try {
      const data = await api("model-search", {
        ...request,
        query: field.value,
      });
      if (!current(id)) return;
      results = data.available;
      stats.textContent = capacity(data.hardware);
      install.disabled = data.hardware.runtime === "occupied";

      status.textContent = results.length
        ? results.length +
          (results.length === 1 ? " variant fits." : " variants fit.")
        : data.matched
          ? "No additional variants fit the current free memory and disk."
          : "No downloadable chat models found. Try another family or size.";
      if (data.failures)
        status.textContent += " Some registry entries could not be read.";
      if (!results.length) return;
      if (install.disabled)
        status.textContent +=
          " This port runs another service. Choose an unused remote port for Ollama.";
      else if (data.hardware.runtime !== "running")
        status.textContent +=
          data.hardware.runtime === "absent"
            ? " Setup will install Ollama for your account."
            : " Setup will start Ollama.";
      list.replaceChildren(
        ...results.map(
          (m) =>
            new Option(
              m.name +
                " · " +
                (m.installed ? "Installed" : m.size + " GB") +
                " · " +
                m.fit,
              m.name,
            ),
        ),
      );
      matches.hidden = false;
      showSelection();
    } catch (e) {
      if (current(id)) status.textContent = e.message;
    }
  }
  field.oninput = () => {
    invalidate();
    if (field.value.trim()) {
      status.textContent = "Searching…";
      timer = setTimeout(run, 500);
    } else
      status.textContent =
        "Search with an empty field to browse popular models.";
  };
  field.onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      run();
    }
  };
  search.onclick = run;
  install.onclick = async () => {
    const request = target(),
      model = list.value,
      remote = request.service === "ssh";
    const testOnly = remote && results[list.selectedIndex].installed;
    const warning = testOnly
      ? "Run the worker test for " + model + " on " + request.endpoint + "?"
      : remote
        ? "Set up " +
          model +
          " on " +
          request.endpoint +
          "? This may install Ollama in your account, start a loopback server accessible to other users on that machine, and download " +
          results[list.selectedIndex].size +
          " GB of weights. A short chat test will run."
        : "Download " +
          list.selectedOptions[0].text +
          " to " +
          request.endpoint +
          "?";
    if (!confirm(warning)) return;
    const id = generation;
    const controls = [
      runtime,
      endpoint,
      field,
      search,
      install,
      list,
      submit,
      find("[data-action=models]") || find("[data-action=discover]"),
    ];
    if (remote)
      controls.push(find("#ssh-connect"), find("#ssh-setup"), find("#served"));
    controls.forEach((el) => (el.disabled = true));
    status.textContent = remote
      ? "Setting up and testing on the server… This may take several minutes."
      : "Downloading… This may take several minutes.";
    try {
      let result = await api("install", {
        ...request,
        model,
        testOnly,
        confirm: true,
      });
      while (current(id) && result.status === "downloading" && result.job) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        result = await api("install", { ...request, job: result.job });
        if (result.bytes)
          status.textContent =
            "Downloaded " + (result.bytes / 1e9).toFixed(2) + " GB";
      }
      if (!current(id)) return;
      if (!["completed", "already_downloaded"].includes(result.status))
        throw Error("Download " + result.status + ". Check the model server.");
      matches.hidden = true;
      stats.textContent = "";
      if (remote) {
        delete endpoint.dataset.selected;
        find("#served").value = "";
        find("[name=model]").value = result.model;
        find("#models").closest("label").hidden = true;
        status.textContent =
          (result.reused ? "Reused " : "Installed ") +
          result.model +
          ". Worker test passed. Ready to add.";
      } else {
        status.textContent =
          "Download complete. Choose the installed model below.";
        const data = await api("discover", request);
        if (!current(id)) return;
        const models = find("[name=model]");
        models.replaceChildren(
          new Option("Select the installed model", ""),
          ...data.models.map((m) => new Option(m, m)),
        );
        if (data.models.includes(model)) models.value = model;
      }
    } catch (e) {
      if (current(id)) status.textContent = e.message;
    } finally {
      controls.forEach((el) => (el.disabled = false));
    }
  };
  reset();
  return reset;
}

export const sshPanel = `
<section id="ssh-panel" hidden>
  <label hidden id="ssh-login">SSH password<input type="password" id="ssh-password" autocomplete="off" maxlength="1024"></label>
  <div class="actions">
   <button id="ssh-connect" type="button">Connect</button>
   <button id="ssh-setup" type="button" class="primary">Set up server</button>
  </div>
  <p id="ssh-status" role="status"></p>
  <div id="inventory" hidden>
   <label hidden>Ready on this server<select id="served"></select></label>
   <details id="cached" hidden><summary></summary><p>Weights found in your account. These may be incomplete or require a separate runtime.</p><ul></ul></details>
  </div>
</section>`;

export function sshConnection(modal, api, resetSearch) {
  const find = (selector) => modal.querySelector(selector);
  const panel = find("#ssh-panel"),
    host = find("[name=endpoint]"),
    provider = find("[name=provider]"),
    login = find("#ssh-login"),
    secret = find("#ssh-password"),
    connect = find("#ssh-connect"),
    setup = find("#ssh-setup"),
    status = find("#ssh-status"),
    inventory = find("#inventory"),
    served = find("#served"),
    cached = find("#cached"),
    model = find("[name=model]"),
    submit = find("[type=submit]"),
    search = find("#catalog");
  let generation = 0,
    pending = false;
  const reset = () => {
    generation++;
    pending = false;
    delete host.dataset.setup;
    delete host.dataset.selected;
    secret.value = "";
    login.hidden = inventory.hidden = true;
    served.replaceChildren();
    cached.querySelector("ul").replaceChildren();
    status.textContent = "";
    panel.hidden = provider.value !== "ssh";
    find("[data-action=models]").hidden = !panel.hidden;
    connect.textContent = "Connect";
    setup.hidden = false;
    if (!panel.hidden) {
      search.hidden = !host.value.match(/:\d+(?:\/v1)?$/);
      submit.disabled = search.hidden;
    }
  };
  served.onchange = () => {
    model.value = served.value;
    host.dataset.selected = served.selectedOptions[0].dataset.endpoint || "";
  };
  model.addEventListener("input", () => {
    served.value = "";
    delete host.dataset.selected;
  });
  async function open(provision) {
    if (!host.reportValidity()) return;
    const id = ++generation;
    const current = () => panel.isConnected && modal.open && generation === id;
    const body = { endpoint: host.value.trim(), setup: provision };
    if (!login.hidden) {
      if (!secret.value) {
        secret.focus();
        return;
      }
      body.password = secret.value;
      secret.value = "";
    }
    const controls = [connect, setup, host, provider, submit];
    controls.forEach((el) => (el.disabled = true));
    status.textContent = provision
      ? "Connecting and preparing Ollama…"
      : "Connecting and checking model services…";
    find(".error").textContent = "";
    try {
      const data = await api("ssh", body);
      if (!current()) return;
      if (data.password_required) {
        pending = provision;
        login.hidden = false;
        setup.hidden = true;
        connect.textContent = provision ? "Sign in & set up" : "Sign in";
        status.textContent =
          "No working SSH key found. Myrmia uses the password for this connection only.";
        secret.focus();
        return;
      }
      login.hidden = true;
      connect.textContent = "Refresh";
      setup.hidden = data.runtime === "running";
      inventory.hidden = false;
      host.dataset.setup = data.endpoint;
      delete host.dataset.selected;
      resetSearch();
      search.hidden = false;
      model.value = "";
      served.replaceChildren(
        new Option("Choose a model", ""),
        ...data.served.map((row) => {
          const option = new Option(
            row.model + " · " + row.endpoint.split(":").at(-1).split("/")[0],
            row.model,
          );
          option.dataset.endpoint = row.endpoint;
          return option;
        }),
      );
      served.closest("label").hidden = !data.served.length;
      if (data.served.length === 1) {
        served.selectedIndex = 1;
        served.onchange();
      }
      cached.hidden = !data.cached.length;
      cached.querySelector("summary").textContent =
        "Cached weights · " + data.cached.length;
      cached.querySelector("ul").replaceChildren(
        ...data.cached.map(([source, name]) => {
          const el = document.createElement("li");
          el.textContent = name + " · " + source;
          return el;
        }),
      );
      status.textContent =
        (data.runtime === "running" ? "Ollama ready" : "Connected") +
        " · " +
        data.served.length +
        " served · " +
        capacity(data.hardware);
    } catch (e) {
      if (current()) status.textContent = e.message;
    } finally {
      delete body.password;
      controls.forEach((el) => (el.disabled = false));
      if (current()) submit.disabled = !host.dataset.setup && search.hidden;
    }
  }
  connect.onclick = () => open(login.hidden ? false : pending);
  setup.onclick = () => open(true);
  for (const field of [host, secret])
    field.onkeydown = (e) => {
      if (e.key === "Enter" && !panel.hidden) {
        e.preventDefault();
        connect.click();
      }
    };
  return reset;
}
