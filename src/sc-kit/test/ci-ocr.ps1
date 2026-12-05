# 슬랙 지휘 봇 윈도우판 시험의 글자 읽기 묶음(DESIGN 22-7): 한국어 언어 팩 깔기와 그림 글자 읽기 칸. 혼자 돌지 않고 test\ci.ps1 이
#   점 찍어 불러 씀(같은 범위의 Check · $Node · $Repo · $Root · $Base · $Ps51 를 씀).
#   Actions 의 ocr 잡은 이 파일이나 ci.ps1 머리 「ci-part ocr」 줄의 글자 읽기 파일이 바뀐 push 에서만 돎(ci.ps1 의 다른 칸을 고쳐도 안 돎)

# 봇은 한국어 글자 읽기가 없으면 그림을 막음(ocr-win.ps1). 러너(영어 윈도우)에는 없어 CI 에서만 깖(관리자 러너, 버리는 PC).
#   깔기가 10~25분 걸려(시험 실행) 시험 맨 앞에서 뒤로 돌리고 글자 읽기 칸 앞에서 기다림. 못 깔면 그 칸은 「못 봄」.
#   깔기 시작 · 끝은 시험 폴더 밖(러너 임시 폴더) 파일에 남겨, 같은 잡의 뒤 셸은 다 깔았으면 다시 안 깔고, 아직 까는 중이면 새로 띄우지 않고
#   첫 시작부터 센 같은 상한까지 기다림(DISM 을 둘 띄우거나 상한을 셸마다 다시 세면 잡 45분을 넘음). 깔기 앞뒤의 Get-WindowsCapability 는
#   한 번에 4~8분이라 부르지 않음(시험 실행: 뒤 셸이 확인만으로 477초). 깔렸는지는 글자 읽기 칸이 봄
function Start-OcrKoPack {
    $script:OcrKo = $null
    $script:OcrKoWait = $false
    $script:OcrKoOut = Join-Path $Base 'sc-ci-ocr-ko.txt'
    $began = Join-Path $Base 'sc-ci-ocr-ko-start.txt'
    $script:OcrKoStart = Get-Date
    $script:OcrKoPrev = $(if (Test-Path -LiteralPath $script:OcrKoOut) { "$(Get-Content -Raw -LiteralPath $script:OcrKoOut)".Trim() } else { '' })
    if (-not $env:GITHUB_ACTIONS -or $script:OcrKoPrev -eq 'Installed') { return }
    if (-not $script:OcrKoPrev -and (Test-Path -LiteralPath $began)) {
        try { $script:OcrKoStart = (New-Object DateTime ([long]"$(Get-Content -Raw -LiteralPath $began)".Trim()), ([DateTimeKind]::Utc)).ToLocalTime() } catch { }
        $script:OcrKoWait = $true
        return
    }
    [System.IO.File]::WriteAllText($began, [DateTime]::UtcNow.Ticks.ToString())
    $out = $script:OcrKoOut
    $capPs = Join-Path $Root 'ocr-ko.ps1'
    $capCmd = "try { `$null = Add-WindowsCapability -Online -Name 'Language.OCR~~~ko-KR~0.0.1.0'; 'Installed' | Out-File -Encoding ascii '$out' } catch { ('error ' + `$_.Exception.Message) | Out-File -Encoding ascii '$out' }`n"
    [System.IO.File]::WriteAllText($capPs, $capCmd, (New-Object System.Text.UTF8Encoding($false)))
    try { $script:OcrKo = Start-Process -FilePath $Ps51 -ArgumentList @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $capPs + '"')) -WindowStyle Hidden -PassThru } catch { Write-Output ('한국어 글자 읽기 언어 팩 깔기 시작 실패: ' + $_.Exception.Message) }
}

# 뒤로 돌린 깔기를 시험 시작부터 CapMin 분까지 기다린 뒤 글자 읽기 칸 둘
function Invoke-OcrChecks {
    param([int]$CapMin)
    if ($script:OcrKo -or $script:OcrKoWait) {
        $left = [int][Math]::Max(0, ($CapMin * 60000) - ((Get-Date) - $script:OcrKoStart).TotalMilliseconds)
        if ($script:OcrKo) { $done = $script:OcrKo.WaitForExit($left) }
        else {
            # 앞 셸이 띄운 깔기(이 셸의 자식이 아님): 끝 표시 파일이 생길 때까지 5초마다 봄
            $until = (Get-Date).AddMilliseconds($left)
            while (-not (Test-Path -LiteralPath $script:OcrKoOut) -and (Get-Date) -lt $until) { Start-Sleep -Seconds 5 }
            $done = Test-Path -LiteralPath $script:OcrKoOut
        }
        $st = $(if (Test-Path -LiteralPath $script:OcrKoOut) { "$(Get-Content -Raw -LiteralPath $script:OcrKoOut)".Trim() } else { '' })
        Write-Output ('한국어 글자 읽기 언어 팩: ' + $(if ($done) { $st } else { "아직 까는 중(첫 깔기 시작 ${CapMin}분 넘음)" }) + ', 첫 깔기 시작부터 ' + [int]((Get-Date) - $script:OcrKoStart).TotalSeconds + '초')
    } elseif ($script:OcrKoPrev) {
        Write-Output ('한국어 글자 읽기 언어 팩: 앞 셸에서 ' + $script:OcrKoPrev)
    }
    Check '그림 글자 읽기: 본보기 그림의 가짜 번호' {
        $code = "Promise.all([import('./bot/lib/image.mjs'), import('./bot/lib/text.mjs')]).then(async ([m, t]) => { const r = await m.ocrText('bot/lib/ocr-check.png'); console.log(JSON.stringify({ ok: r.ok, why: r.why || '', pii: r.ok ? t.findPii(r.text) : '', n: r.ok ? r.text.length : 0 })); })"
        Push-Location $Repo
        try { $r = Invoke-Native $Node @('-e', $code) 180 } finally { Pop-Location }
        $j = $null
        try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
        if (-not $j) { Fail ('결과를 못 읽음: ' + $r.Out + ' ' + $r.Err); return }
        if (-not $j.ok) { if ($j.why -match '언어 팩|못 불러옴') { Skip ('이 윈도우에서 글자 읽기 불가: ' + $j.why) } else { Fail $j.why }; return }
        if ($j.pii -eq '휴대폰 번호') { Pass ("읽은 글자 $($j.n)자") } else { Fail ("번호를 못 찾음(읽은 글자 $($j.n)자)") }
    }
    Check '그림 글자 읽기: 긴 캡처 맨 아래 번호' {
        $code = "Promise.all([import('./bot/lib/image.mjs'), import('./bot/lib/text.mjs')]).then(async ([m, t]) => { const r = await m.ocrText('test/ocr-tall.png'); console.log(JSON.stringify({ ok: r.ok, why: r.why || '', pii: r.ok ? t.findPii(r.text) : '', n: r.ok ? r.text.length : 0, tail: r.ok ? r.text.slice(-160).replace(/\s+/g, ' ') : '' })); })"
        Push-Location $Repo
        try { $r = Invoke-Native $Node @('-e', $code) 180 } finally { Pop-Location }
        $j = $null
        try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
        if (-not $j) { Fail ('결과를 못 읽음: ' + $r.Out + ' ' + $r.Err); return }
        if (-not $j.ok) { Skip ('이 윈도우에서 글자 읽기 불가: ' + $j.why); return }
        if ($j.pii) { Pass $j.pii } else { Fail ("번호를 못 찾음(읽은 글자 $($j.n)자, 끝: " + $j.tail + ')') }
    }
}
