# =====================================================================
# 알파노트 US - 미국 주도주 스크리너 실행 래퍼 (Windows 작업 스케줄러용)
#  - 작업명: 미국주도주_0915_선별 (평일 09:15 부터 1시간 간격으로 13:15 까지 확인)
#  - 새 미국 거래일이 없으면(주말·미국 휴장·이미 처리함) 파이썬이 2~3초 만에 그냥 끝난다.
#    그래서 시간 가드가 따로 없고, 하루에 여러 번 불러도 한 번만 계산·발송한다.
#  - 빠진 거래일(PC 가 꺼져 있던 날)은 다음 실행 때 자동으로 채운다.
#  - 이 폴더가 git 저장소이고 origin 이 있으면 결과를 올린다(= 사이트 게시). 없으면 PC 에만 남는다.
#  - UTF-8 BOM 으로 저장할 것(작업 스케줄러의 PowerShell 5.1 이 한글 경로를 깨뜨린다).
# =====================================================================
param([switch]$Force)   # -Force : 가장 최근 거래일을 다시 계산(텔레그램은 같은 날짜면 다시 보내지 않음)

$proj = 'C:\Users\SAMSUNG\Desktop\클로드코드\us-alphanote'
$py   = 'C:\Users\SAMSUNG\AppData\Local\Programs\Python\Python311\python.exe'

Set-Location $proj
$env:PYTHONUTF8       = '1'
$env:PYTHONIOENCODING = 'utf-8'

$logDir = Join-Path $proj 'logs'
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir | Out-Null }
$log = Join-Path $logDir ("us_{0}.log" -f (Get-Date -Format 'yyyyMMdd'))
"$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) [start]" | Add-Content -Path $log -Encoding UTF8

$extra = ''
if ($Force) { $extra = ' --force' }
& cmd /c "`"$py`" -u us_screener.py$extra >> `"$log`" 2>&1"
$rc = $LASTEXITCODE
"$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) [end] exit $rc" | Add-Content -Path $log -Encoding UTF8
if ($rc -ne 0) { exit $rc }

# --- 게시: 이 폴더가 자체 git 저장소이고 원격(origin)이 있을 때만 ---
if ((Test-Path (Join-Path $proj '.git')) -and (& git -C $proj remote 2>$null | Where-Object { $_ -eq 'origin' })) {
    $ErrorActionPreference = 'Continue'
    & git -C $proj add docs data 2>&1 | Add-Content -Path $log -Encoding UTF8
    & git -C $proj diff --staged --quiet
    if ($LASTEXITCODE -ne 0) {
        & git -C $proj commit -m "us: $(Get-Date -Format 'yyyy-MM-dd')" 2>&1 | Add-Content -Path $log -Encoding UTF8
        . (Join-Path (Split-Path $proj -Parent) 'git_sync.ps1')
        if (Sync-Push -Log $log -Repo $proj -Resolve docs, data) {
            "[git] push OK" | Add-Content -Path $log -Encoding UTF8
        } else {
            "[git] PUSH FAILED - check log" | Add-Content -Path $log -Encoding UTF8
            exit 1
        }
    } else {
        "[git] no change - skip push" | Add-Content -Path $log -Encoding UTF8
    }
}
exit 0
