const url = new URL(location.href);
if (url.protocol !== "file:" && url.pathname.endsWith("/index.html")) {
  url.pathname = url.pathname.slice(0, -"index.html".length);
  history.replaceState(null, "", url);
}

const eventPeriods = [...document.querySelectorAll("[data-event-schedule]")];
if (eventPeriods.length) {
  const activeEvents = document.querySelector("#events-active");
  const archivedEvents = document.querySelector("#events-archive");

  function refreshEventPeriods() {
    const now = Date.now();
    for (const period of eventPeriods) {
      const starts = Date.parse(period.dataset.eventStart);
      const ends = Date.parse(period.dataset.eventEnd);
      let status = "Срок не подтверждён";
      if (ends <= now) status = "Завершён";
      else if (starts > now) status = "Скоро";
      else if (ends > now) status = "Идёт";
      period.querySelector("[data-event-status]").textContent = status;

      const card = period.closest(".card");
      const list = status === "Идёт" ? activeEvents : archivedEvents;
      if (card && list && card.parentElement !== list) list.append(card);
    }
    if (activeEvents && archivedEvents) {
      document.querySelector("#events-empty").hidden = Boolean(activeEvents.childElementCount);
      document.querySelector("#events-other").hidden = !archivedEvents.childElementCount;
    }
  }

  refreshEventPeriods();
  setInterval(refreshEventPeriods, 15_000);
  addEventListener("pageshow", refreshEventPeriods);
}
