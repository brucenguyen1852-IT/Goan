Pod::Spec.new do |s|
  s.name           = 'TripCard'
  s.version        = '1.0.0'
  s.summary        = 'Thẻ chuyến trên màn hình khoá'
  s.description    = s.summary
  s.license        = 'UNLICENSED'
  s.author         = 'GoAn'
  s.homepage       = 'https://goan.dpdns.org'
  s.platforms      = { :ios => '16.4' }
  s.swift_version  = '5.9'
  s.source         = { git: '' }
  s.static_framework = true

  s.dependency 'ExpoModulesCore'

  s.source_files = "**/*.{h,m,swift}"
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
