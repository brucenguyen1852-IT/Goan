module.exports = function (api) {
  api.cache(true);
  // zustand (bản ESM) dùng import.meta.env — trình duyệt báo lỗi nếu không chuyển đổi khi chạy web.
  return { presets: [["babel-preset-expo", { unstable_transformImportMeta: true }]] };
};
