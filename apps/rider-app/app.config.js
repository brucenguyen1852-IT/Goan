const FIRST_GOOGLE_BUILD = 10;

module.exports = ({ config }) => {
  const apiKey = process.env.GOOGLE_MAPS_ANDROID_KEY;
  if (!apiKey) {
    if (config.android.versionCode >= FIRST_GOOGLE_BUILD) throw new Error("Thiếu GOOGLE_MAPS_ANDROID_KEY: từ bản 10 trở đi app Android phải có khoá Google Maps");
    return config;
  }
  return {
    ...config,
    android: { ...config.android, versionCode: Math.max(config.android.versionCode, FIRST_GOOGLE_BUILD), config: { ...config.android.config, googleMaps: { apiKey } } },
    extra: { ...config.extra, googleMaps: true },
  };
};
