async function get(path) {
  const res = await fetch('https://api.shop.example' + path);
  return res.json();
}
module.exports = { get };
