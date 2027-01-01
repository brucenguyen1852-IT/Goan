const fs = require("fs");
const path = require("path");
const { withInfoPlist, withXcodeProject } = require("expo/config-plugins");

const TARGET = "TripCardWidget";
const SWIFT = ["TripCardWidget.swift", "TripCardAttributes.swift"];

const plist = (version, build) => `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>vi</string>
  <key>CFBundleDisplayName</key>
  <string>GoAn</string>
  <key>CFBundleExecutable</key>
  <string>$(EXECUTABLE_NAME)</string>
  <key>CFBundleIdentifier</key>
  <string>$(PRODUCT_BUNDLE_IDENTIFIER)</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>$(PRODUCT_NAME)</string>
  <key>CFBundlePackageType</key>
  <string>$(PRODUCT_BUNDLE_PACKAGE_TYPE)</string>
  <key>CFBundleShortVersionString</key>
  <string>${version}</string>
  <key>CFBundleVersion</key>
  <string>${build}</string>
  <key>NSExtension</key>
  <dict>
    <key>NSExtensionPointIdentifier</key>
    <string>com.apple.widgetkit-extension</string>
  </dict>
</dict>
</plist>
`;

function withTarget(config) {
  return withXcodeProject(config, (mod) => {
    const folder = path.join(mod.modRequest.platformProjectRoot, TARGET);
    fs.rmSync(folder, { recursive: true, force: true });
    fs.cpSync(path.join(__dirname, "widget"), folder, { recursive: true });
    fs.copyFileSync(path.join(__dirname, "ios/TripCardAttributes.swift"), path.join(folder, "TripCardAttributes.swift"));
    fs.writeFileSync(path.join(folder, "Info.plist"), plist(mod.version ?? "1.0.0", mod.ios?.buildNumber ?? "1"));

    const project = mod.modResults;
    if (project.pbxTargetByName(TARGET)) return mod;
    const objects = project.hash.project.objects;
    objects.PBXTargetDependency ??= {};
    objects.PBXContainerItemProxy ??= {};

    const target = project.addTarget(TARGET, "app_extension", TARGET, `${mod.ios.bundleIdentifier}.tripcard`);
    const group = project.addPbxGroup([...SWIFT, "Assets.xcassets", "Info.plist"], TARGET, TARGET);
    project.addToPbxGroup(group.uuid, project.getFirstProject().firstProject.mainGroup);
    project.addBuildPhase(SWIFT, "PBXSourcesBuildPhase", "Sources", target.uuid);
    project.addBuildPhase(["Assets.xcassets"], "PBXResourcesBuildPhase", "Resources", target.uuid);
    project.addBuildPhase([], "PBXFrameworksBuildPhase", "Frameworks", target.uuid);

    const lists = project.pbxXCConfigurationList();
    const builds = project.pbxXCBuildConfigurationSection();
    for (const { value } of lists[target.pbxNativeTarget.buildConfigurationList].buildConfigurations) {
      Object.assign(builds[value].buildSettings, {
        INFOPLIST_FILE: `${TARGET}/Info.plist`,
        IPHONEOS_DEPLOYMENT_TARGET: "16.4",
        TARGETED_DEVICE_FAMILY: '"1"',
        SWIFT_VERSION: "5.0",
        CODE_SIGN_STYLE: "Automatic",
        GENERATE_INFOPLIST_FILE: "NO",
        ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME: '""',
        LD_RUNPATH_SEARCH_PATHS: '"$(inherited) @executable_path/Frameworks @executable_path/../../Frameworks"',
      });
    }
    return mod;
  });
}

module.exports = (config) => {
  const ios = (config.extra ??= {}).eas ??= {};
  const experimental = (((ios.build ??= {}).experimental ??= {}).ios ??= {});
  experimental.appExtensions = [{ targetName: TARGET, bundleIdentifier: `${config.ios.bundleIdentifier}.tripcard` }];
  return withTarget(withInfoPlist(config, (mod) => {
    mod.modResults.NSSupportsLiveActivities = true;
    mod.modResults.NSSupportsLiveActivitiesFrequentUpdates = true;
    return mod;
  }));
};
