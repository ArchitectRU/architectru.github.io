const url = new URL(location.href);
if (url.protocol !== "file:" && url.pathname.endsWith("/index.html")) {
  url.pathname = url.pathname.slice(0, -"index.html".length);
  history.replaceState(null, "", url);
}

const eventPeriods = [...document.querySelectorAll("[data-event-schedule]")];
if (eventPeriods.length) {
  const activeEvents = document.querySelector("#events-active");
  const archivedEvents = document.querySelector("#events-archive");
  const scheduledEvents = document.querySelector("#events-scheduled");
  const openEvents = document.querySelector("#events-open");

  function refreshEventPeriods() {
    const now = Date.now();
    for (const period of eventPeriods) {
      const starts = Date.parse(period.dataset.eventStart);
      const ends = Date.parse(period.dataset.eventEnd);
      let status = "Срок не подтверждён";
      if (ends <= now) status = "Завершён";
      else if (starts > now) status = "Скоро";
      else if (ends > now || period.hasAttribute("data-event-open")) status = "Идёт";
      period.querySelector("[data-event-status]").textContent = status;

      const card = period.closest(".card");
      let list = archivedEvents;
      if (status === "Скоро") list = scheduledEvents;
      if (status === "Идёт") list = Number.isFinite(ends) ? activeEvents : openEvents;
      if (card && list && card.parentElement !== list) {
        const next = list === activeEvents && [...list.children].find(entry =>
          Date.parse(entry.querySelector("[data-event-end]").dataset.eventEnd) > ends
        );
        list.insertBefore(card, next || null);
      }
    }
    if (activeEvents && archivedEvents) {
      document.querySelector("#events-empty").hidden = Boolean(activeEvents.childElementCount);
      document.querySelector("#events-other").hidden = !archivedEvents.childElementCount;
      if (scheduledEvents) scheduledEvents.parentElement.hidden = !scheduledEvents.childElementCount;
      if (openEvents) openEvents.parentElement.hidden = !openEvents.childElementCount;
    }
  }

  refreshEventPeriods();
  setInterval(refreshEventPeriods, 15_000);
  addEventListener("pageshow", refreshEventPeriods);
}
