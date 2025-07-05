// host_messages.js - works exactly like recordings.js, but for host messages

function loadHostMessages() {
  console.log("Loading host messages...");

  fetch("/api/host_messages?t=" + new Date().getTime())
    .then((response) => {
      if (!response.ok) throw new Error("API error: " + response.status);
      return response.json();
    })
    .then((files) => {
      const list = document.getElementById("host-message-list");
      if (!list) return;
      list.innerHTML = "";

      if (!files || files.length === 0) {
        list.innerHTML = `
          <tr><td colspan="5" class="text-center py-6 text-gray-500">
            <i class="fas fa-comment-slash text-4xl mb-2"></i><br/>
            No host messages available.
          </td></tr>
        `;
        document.getElementById("download-selected-host").classList.add("hidden");
        return;
      }

      document.getElementById("download-selected-host").classList.remove("hidden");
      files.forEach((filename) => {
        const row = createHostMessageRow(filename);
        list.appendChild(row);
      });
      setupHostMessageListeners();
      initPlyr();
    })
    .catch((err) => {
      console.error("Failed to load host messages:", err);
    });
}

function createHostMessageRow(filename) {
  const dateTime = parseDateTime(filename);
  const formattedDate = moment(dateTime).format("MMMM D, YYYY [at] h:mm A");
  const row = document.createElement("tr");
  row.className = "host-message-item border-b hover:bg-gray-100 dark:hover:bg-gray-800";
  row.dataset.filename = filename;
  row.innerHTML = `
    <td class="p-2 text-center"><input type="checkbox" class="message-checkbox"></td>
    <td class="p-2">
      <span class="message-name font-semibold">${filename}</span>
    </td>
    <td class="p-2">
      <audio class="audio-player" src="/host_messages/${filename}"></audio>
    </td>
    <td class="p-2 text-sm">${formattedDate}</td>
    <td class="p-2">
      <button class="delete-button bg-red-500 text-white rounded px-3 py-1">Delete</button>
    </td>
  `;
  return row;
}

function setupHostMessageListeners() {
  document.getElementById("select-all-host").addEventListener("change", function () {
    const checked = this.checked;
    document.querySelectorAll(".message-checkbox").forEach(cb => cb.checked = checked);
  });

  document.getElementById("download-selected-host").addEventListener("click", function () {
    const files = Array.from(document.querySelectorAll(".message-checkbox:checked"))
      .map(cb => cb.closest("tr").dataset.filename);

    if (files.length === 0) return alert("Select at least one message to download.");

    const form = document.createElement("form");
    form.method = "POST";
    form.action = "/download-selected"; // reuse the same route if you want or create a new one

    files.forEach(name => {
      const input = document.createElement("input");
      input.type = "hidden";
      input.name = "files[]";
      input.value = name;
      form.appendChild(input);
    });

    document.body.appendChild(form);
    form.submit();
    document.body.removeChild(form);
  });
  
  document.getElementById("delete-selected-host").addEventListener("click", function () {
    const selected = Array.from(document.querySelectorAll(".message-checkbox:checked"))
      .map(cb => cb.closest("tr").dataset.filename);

    if (selected.length === 0) return alert("Select at least one message to delete.");

    if (!confirm(`Are you sure you want to delete ${selected.length} message(s)?`)) return;

    Promise.all(
      selected.map(name =>
        fetch(`/delete-host-message/${name}`, { method: "POST" }).then(res => res.json())
      )
    ).then(results => {
      const failed = results.filter(r => !r.success);
      if (failed.length > 0) {
        alert(`Some deletions failed: ${failed.length}`);
      }
      loadHostMessages();
    });
  });

  document.querySelectorAll(".delete-button").forEach(btn => {
    btn.addEventListener("click", function () {
      const row = btn.closest("tr");
      const filename = row.dataset.filename;
      if (!confirm(`Delete ${filename}?`)) return;

      fetch(`/delete-host-message/${filename}`, { method: "POST" })
        .then(res => res.json())
        .then(data => {
          if (data.success) loadHostMessages();
        });
    });
  });
}

function initPlyr() {
  document.querySelectorAll("audio").forEach(audio => {
    audio.preload = "metadata";
    new Plyr(audio, {
      controls: ["play", "progress", "current-time", "duration", "mute", "volume"],
      iconUrl: "/static/plyr/plyr.svg"
    });
  });
}

function parseDateTime(filename) {
  const match = filename.match(/(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})/);
  return match ? match[1] : new Date().toISOString();
}

document.addEventListener("DOMContentLoaded", function () {
  loadHostMessages();
});
