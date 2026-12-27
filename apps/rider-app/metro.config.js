const { getDefaultConfig } = require("expo/metro-config");
const http = require("http");
const path = require("path");

const projectRoot = __dirname;
const workspaceRoot = path.resolve(projectRoot, "../..");
const config = getDefaultConfig(projectRoot);
config.watchFolders = [workspaceRoot];
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, "node_modules"),
  path.resolve(workspaceRoot, "node_modules"),
];
config.resolver.disableHierarchicalLookup = true;

const upstream = config.resolver.resolveRequest;
config.resolver.resolveRequest = (context, moduleName, platform) => {
  if (platform === "web" && moduleName === "react-native-maps") {
    return { type: "sourceFile", filePath: path.resolve(workspaceRoot, "packages/mobile/src/maps.web.tsx") };
  }
  const adapter = path.resolve(workspaceRoot, "packages/mobile/src/maps.native.tsx");
  if (platform !== "web" && moduleName === "react-native-maps" && context.originModulePath !== adapter) {
    return { type: "sourceFile", filePath: adapter };
  }
  return (upstream ?? context.resolveRequest)(context, moduleName, platform);
};

const API = process.env.GOAN_API_PROXY ?? "http://127.0.0.1:8000";
config.server = {
  ...config.server,
  enhanceMiddleware: (middleware) => (req, res, next) => {
    if (!req.url.startsWith("/api/")) return middleware(req, res, next);
    const target = new URL(req.url, API);
    const proxied = http.request(target, { method: req.method, headers: { ...req.headers, host: target.host } }, (up) => {
      res.writeHead(up.statusCode ?? 502, up.headers);
      up.pipe(res);
    });
    proxied.on("error", () => {
      res.writeHead(502, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: { message: "Không kết nối được API ở cổng 8000. Kiểm tra chay-goan.command còn chạy." } }));
    });
    req.pipe(proxied);
  },
};
module.exports = config;
