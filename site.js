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

  const newEvents = document.querySelector("#events-new");
  const endingEvents = document.querySelector("#events-ending");
  const urgentWindow = 5 * day;

  function remaining(milliseconds) {
    const minutes = Math.ceil(milliseconds / 60_000);
    const days = Math.floor(minutes / 1440);
    const hours = Math.floor((minutes % 1440) / 60);
    if (days) return `${days} д ${hours} ч`;
    if (hours) return `${hours} ч ${minutes % 60} мин`;
    return `${minutes} мин`;
  }

  function sortBy(list, key) {
    [...list.children].sort((a, b) => key(a) - key(b)).forEach((card, index) => {
      if (list.children[index] !== card) list.insertBefore(card, list.children[index]);
    });
  }

  function refreshEventPeriods() {
    const now = Date.now();
    const today = Math.floor((now + 3 * 3_600_000) / day);
    for (const period of eventPeriods) {
      const starts = Date.parse(period.dataset.eventStart);
      const ends = Date.parse(period.dataset.eventEnd);
      let status = "Срок не подтверждён";
      if (ends <= now) status = "Завершён";
      else if (starts > now) status = "Скоро";
      else if (ends > now || period.hasAttribute("data-event-open")) status = "Идёт";
      const badge = period.querySelector("[data-event-status]");
      const urgent = status === "Идёт" && ends - now <= (activeEvents ? urgentWindow : 3 * day);
      badge.textContent = urgent ? "Скоро закончится" : status;
      badge.toggleAttribute("data-urgent", urgent);

      const card = period.closest(".card");
      if (!card || !activeEvents) continue;
      const dates = period.querySelector(".event-dates");
      if (!dates.title) dates.title = dates.textContent;
      const dateLabel = dates.title;
      if (status === "Скоро") dates.textContent = "Начнётся через " + remaining(starts - now);
      else if (status === "Идёт" && period.dataset.eventEndLabel) dates.textContent = period.dataset.eventEndLabel;
      else if (status === "Идёт" && Number.isFinite(ends)) dates.textContent = "Осталось " + remaining(ends - now);
      else dates.textContent = period.hasAttribute("data-event-open") ? "До отдельного объявления" : dateLabel;
      period.classList.add("event-countdown");
      const age = today - Date.parse(card.dataset.eventPublished) / day;
      let list = archivedEvents;
      if (status === "Скоро") list = scheduledEvents;
      if (status === "Идёт") {
        if (!Number.isFinite(ends)) list = openEvents;
        else if (age >= 0 && age <= 3) list = newEvents;
        else if (urgent) list = endingEvents;
        else list = activeEvents;
      }
      if (card && list && card.parentElement !== list) {
        list.append(card);
      }
    }
    if (activeEvents && archivedEvents) {
      const endTime = card => Date.parse(card.querySelector("[data-event-end]").dataset.eventEnd);
      sortBy(newEvents, card => -Date.parse(card.dataset.eventPublished));
      sortBy(endingEvents, endTime);
      sortBy(activeEvents, endTime);
      sortBy(scheduledEvents, card => Date.parse(card.querySelector("[data-event-start]").dataset.eventStart));
      for (const list of [newEvents, endingEvents, activeEvents]) {
        list.parentElement.hidden = !list.childElementCount;
      }
      activeEvents.parentElement.hidden = !activeEvents.childElementCount &&
        Boolean(newEvents.childElementCount || endingEvents.childElementCount);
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
