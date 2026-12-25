function drawCounts(counts, numbers, active) {
  counts.replaceChildren();
  if (!numbers.length) return;
  const native = document.documentElement.dataset.baDesign === "native";
  for (const index of native ? [0, 1, 2] : [2, 0, 1]) {
    const number = document.createElement(!native && index === 2 ? "b" : "span");
    if (native) number.className = ["new-count", "learn-count", "review-count"][index];
    number.textContent = numbers[index];
    number.classList.toggle("current", index === active);
    if (counts.childNodes.length) counts.append(native ? " + " : " · ");
    counts.append(number);
  }
}
