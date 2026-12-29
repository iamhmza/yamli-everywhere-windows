param([switch]$Dev, [switch]$Smoke)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $version = '1.0.4191.47'
    $packages = if ($env:NUGET_PACKAGES) { $env:NUGET_PACKAGES } else { "$HOME\.nuget\packages" }
    $sdk = Join-Path $packages "microsoft.web.webview2\$version"
    $out = 'dist\YamliBlood'
    New-Item -ItemType Directory -Force -Path build, $out | Out-Null
    if (!(Test-Path "$sdk\build\native\include\WebView2.h")) {
        $sdk = "$PSScriptRoot\build\webview2-$version"
        if (!(Test-Path "$sdk\build\native\include\WebView2.h")) {
            $url = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg"
            Invoke-WebRequest $url -OutFile build\webview2.zip -UseBasicParsing
            $hash = (Get-FileHash build\webview2.zip -Algorithm SHA256).Hash
            if ($hash -ne 'F492BBF547D0DA329553B6727435B677579B1E9F91CC9E4A1AD029366D5F23D0') {
                throw 'Unexpected WebView2 SDK package checksum'
            }
            Expand-Archive build\webview2.zip $sdk -Force
        }
    }
    Copy-Item "$sdk\build\native\include\WebView2.h" build
    Copy-Item "$sdk\build\native\x64\WebView2Loader.dll" $out
    Copy-Item "$sdk\LICENSE.txt" "$out\WebView2-LICENSE.txt"
    Copy-Item "$sdk\NOTICE.txt" "$out\WebView2-NOTICE.txt"
    Copy-Item ..\LICENSE, ..\assets\clavier.css, ..\assets\clavier.js, bridge.js, README.md $out
    $html = Get-Content ..\assets\clavier.html -Raw -Encoding UTF8
    $html = $html.Replace('<script src="clavier.js"', '<script src="bridge.js" defer></script><script src="clavier.js"')
    $html = $html.Replace('Ctrl+V','Ctrl+Enter').Replace('converts the last word in place','updates the Arabic preview')
    $html = $html.Replace('Transliteration Provider','Editor provider (inline typing always stays offline)')
    $html = $html.Replace('Yamli Engine (Official Online API - Most accurate)','Yamli online, then Google').Replace('Google Cloud Input Tools Fallback','Google online, then Yamli')
    $html = $html.Replace('9 = ','8 = ').Replace('9ahwa','8ahwa').Replace('data-insert-char="9"', 'data-insert-char="8"')
    Set-Content "$out\clavier.html" $html -Encoding UTF8
    blood check
    if ($LASTEXITCODE) { throw 'Blood check failed' }
    blood test
    if ($LASTEXITCODE) { throw 'Blood tests failed' }
    $mode = if ($Dev) { '--dev' } else { '--release' }
    blood build $mode -o "$out\YamliBlood.exe"
    if ($LASTEXITCODE) { throw 'Blood build failed' }
    if ($Smoke) {
        $app = Start-Process "$out\YamliBlood.exe" -ArgumentList '--smoke' -WindowStyle Hidden -Wait -PassThru
        if ($app.ExitCode) { throw "WebView smoke test failed (exit $($app.ExitCode))" }
        Write-Host 'Clavier smoke test passed'
    }
    $files = @(
        'YamliBlood.exe', 'WebView2Loader.dll', 'bridge.js', 'clavier.js',
        'clavier.css', 'clavier.html', 'LICENSE', 'README.md',
        'WebView2-LICENSE.txt', 'WebView2-NOTICE.txt'
    ) | ForEach-Object { Join-Path $out $_ }
    Compress-Archive -LiteralPath $files -DestinationPath dist\YamliBlood-Windows-x64.zip -Force
} finally {
    Pop-Location
}
