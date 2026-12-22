function drawCounts(counts, numbers, active) {
  counts.replaceChildren();
  for (const index of [2, 0, 1]) {
    const number = document.createElement(index === 2 ? "b" : "span");
    number.textContent = numbers[index];
    number.classList.toggle("current", index === active);
    if (counts.childNodes.length) counts.append(" · ");
    counts.append(number);
  }
}
