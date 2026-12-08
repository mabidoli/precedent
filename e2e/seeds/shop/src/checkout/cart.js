function total(items) {
  return items.reduce((sum, i) => sum + i.cents * i.qty, 0);
}
module.exports = { total };
