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
  const day = 86_400_000;

  function sortActiveEvents(now) {
    const today = Math.floor((now + 3 * 3_600_000) / day);
    const entries = [...activeEvents.children].map(card => {
      const age = today - Date.parse(card.dataset.eventPublished) / day;
      return {card, age, end: Date.parse(card.querySelector("[data-event-end]").dataset.eventEnd)};
    });
    const isNew = ({age}) => age >= 0 && age < 7;
    entries.sort((a, b) => Number(isNew(b)) - Number(isNew(a)) ||
      (isNew(a) && isNew(b) ? a.age - b.age : 0) || a.end - b.end);
    entries.forEach(({card}, index) => {
      if (activeEvents.children[index] !== card) {
        activeEvents.insertBefore(card, activeEvents.children[index] || null);
      }
    });
  }

  function refreshEventPeriods() {
    const now = Date.now();
    for (const period of eventPeriods) {
      const starts = Date.parse(period.dataset.eventStart);
      const ends = Date.parse(period.dataset.eventEnd);
      let status = "Срок не подтверждён";
      if (ends <= now) status = "Завершён";
      else if (starts > now) status = "Скоро";
      else if (ends > now || period.hasAttribute("data-event-open")) status = "Идёт";
      const badge = period.querySelector("[data-event-status]");
      const urgent = status === "Идёт" && ends - now <= 3 * day;
      badge.textContent = urgent ? "Скоро закончится" : status;
      badge.toggleAttribute("data-urgent", urgent);

      const card = period.closest(".card");
      let list = archivedEvents;
      if (status === "Скоро") list = scheduledEvents;
      if (status === "Идёт") list = Number.isFinite(ends) ? activeEvents : openEvents;
      if (card && list && card.parentElement !== list) {
        list.append(card);
      }
    }
    if (activeEvents && archivedEvents) {
      sortActiveEvents(now);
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
