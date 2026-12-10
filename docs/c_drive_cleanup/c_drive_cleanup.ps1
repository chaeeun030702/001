<#
  C 드라이브 진단·정리 스크립트
  사용법 (관리자 PowerShell):
    1) 진단만 (아무것도 지우지 않음):
       powershell -ExecutionPolicy Bypass -File .\c_drive_cleanup.ps1
    2) 정리 (항목마다 y/N 확인):
       powershell -ExecutionPolicy Bypass -File .\c_drive_cleanup.ps1 -Clean
#>
param([switch]$Clean)
$ErrorActionPreference = 'SilentlyContinue'

function Free { [math]::Round((Get-PSDrive C).Free/1GB,2) }
function SizeGB($p){
  if(-not (Test-Path -LiteralPath $p)){ return 0 }
  $s = (Get-ChildItem -LiteralPath $p -Recurse -Force -File | Measure-Object Length -Sum).Sum
  [math]::Round($s/1GB,2)
}
function Ask($q){ (Read-Host "$q [y/N]") -match '^[yY]' }
function Wipe($p){ if(Test-Path -LiteralPath $p){ Get-ChildItem -LiteralPath $p -Force | Remove-Item -Recurse -Force } }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if(-not $isAdmin){ Write-Warning '관리자 권한이 아닙니다. 시스템 항목(업데이트 캐시·최대 절전·DISM)은 건너뜁니다.' }

$before = Free
Write-Host "`n=== C: 여유 공간: $before GB ===`n" -ForegroundColor Cyan

# ---------- 1. 진단 ----------
$items = [ordered]@{
  '사용자 임시 (%TEMP%)'               = $env:TEMP
  'Windows 임시 (C:\Windows\Temp)'     = 'C:\Windows\Temp'
  'Windows 업데이트 다운로드 캐시'      = 'C:\Windows\SoftwareDistribution\Download'
  '배달 최적화 캐시'                    = 'C:\Windows\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache'
  '이전 Windows (Windows.old)'         = 'C:\Windows.old'
  '휴지통'                              = 'C:\$Recycle.Bin'
  '다운로드 폴더'                       = "$env:USERPROFILE\Downloads"
  '크래시 덤프'                         = "$env:LOCALAPPDATA\CrashDumps"
  'npm 캐시'                            = "$env:LOCALAPPDATA\npm-cache"
  'pip 캐시'                            = "$env:LOCALAPPDATA\pip\Cache"
  'NuGet 캐시'                          = "$env:USERPROFILE\.nuget\packages"
  'Gradle 캐시'                         = "$env:USERPROFILE\.gradle\caches"
  'conda 패키지'                        = "$env:USERPROFILE\anaconda3\pkgs"
  'Chrome 캐시'                         = "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Cache"
  'Edge 캐시'                           = "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Cache"
  'Outlook 오프라인 메일(OST)'           = "$env:LOCALAPPDATA\Microsoft\Outlook"
}
Write-Host '[1] 정리 후보 폴더 크기 계산 중... (1~5분 걸릴 수 있습니다. 창을 닫지 마세요)' -ForegroundColor Yellow
$items.GetEnumerator() | ForEach-Object { [pscustomobject]@{ 항목=$_.Key; GB=(SizeGB $_.Value) } } |
  Sort-Object GB -Descending | Format-Table -AutoSize

Write-Host '[2] 시스템 파일' -ForegroundColor Yellow
$hib = Get-Item C:\hiberfil.sys -Force; $pg = Get-Item C:\pagefile.sys -Force
"  최대 절전 파일 hiberfil.sys : {0} GB" -f [math]::Round($hib.Length/1GB,2)
"  페이지 파일 pagefile.sys    : {0} GB (건드리지 않음 권장)" -f [math]::Round($pg.Length/1GB,2)
if($isAdmin){ '  시스템 복원 지점 사용량:'; vssadmin list shadowstorage | Select-String '사용|Used|최대|Maximum' }

Write-Host "`n[3] WSL / Docker 가상 디스크 (vhdx 는 자동으로 줄지 않음)" -ForegroundColor Yellow
@("$env:LOCALAPPDATA\Packages","$env:LOCALAPPDATA\Docker","$env:LOCALAPPDATA\wsl") | ForEach-Object {
  Get-ChildItem $_ -Recurse -Filter *.vhdx -Force -Depth 4 } |
  ForEach-Object { "  {0,8} GB  {1}" -f [math]::Round($_.Length/1GB,2), $_.FullName }

Write-Host "`n[4] 용량 큰 설치 앱 Top 15" -ForegroundColor Yellow
$keys = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
Get-ItemProperty $keys | Where-Object { $_.DisplayName -and $_.EstimatedSize } |
  Sort-Object EstimatedSize -Descending | Select-Object -First 15 DisplayName,
  @{n='GB';e={[math]::Round($_.EstimatedSize/1MB,2)}} | Format-Table -AutoSize

Write-Host '[5] 사용자 폴더 · AppData\Local 큰 폴더 Top 15 계산 중... (몇 분 걸릴 수 있습니다)' -ForegroundColor Yellow
@(Get-ChildItem $env:USERPROFILE -Directory -Force) + @(Get-ChildItem $env:LOCALAPPDATA -Directory -Force) |
  Where-Object { $_.FullName -ne "$env:USERPROFILE\AppData" } |
  ForEach-Object { [pscustomobject]@{ 폴더=$_.FullName; GB=(SizeGB $_.FullName) } } |
  Sort-Object GB -Descending | Select-Object -First 15 | Format-Table -AutoSize

if(-not $Clean){
  Write-Host "`n진단만 했습니다. 정리하려면 -Clean 을 붙여 다시 실행하세요." -ForegroundColor Cyan
  return
}

# ---------- 2. 정리 (항목마다 확인) ----------
Write-Host "`n=== 정리 시작: 항목마다 y 를 눌러야 실행됩니다 ===" -ForegroundColor Cyan

if(Ask '임시 파일(사용자·Windows Temp, 크래시 덤프) 삭제'){
  Wipe $env:TEMP; Wipe 'C:\Windows\Temp'; Wipe "$env:LOCALAPPDATA\CrashDumps"; "  완료" }

if(Ask '휴지통 비우기'){ Clear-RecycleBin -DriveLetter C -Force; "  완료" }

if(Ask '브라우저 캐시(Chrome·Edge) 삭제 — 브라우저를 먼저 닫으세요'){
  Wipe "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Cache"
  Wipe "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Cache"; "  완료" }

if(Ask '개발 도구 캐시(npm·pip·NuGet·Gradle·conda) 삭제 — 다음 빌드 때 다시 내려받습니다'){
  if(Get-Command npm){ npm cache clean --force }
  if(Get-Command pip){ pip cache purge }
  if(Get-Command dotnet){ dotnet nuget locals all --clear }
  if(Get-Command conda){ conda clean --all -y }
  Wipe "$env:USERPROFILE\.gradle\caches"; "  완료" }

if($isAdmin){
  if(Ask 'Windows 업데이트 다운로드 캐시 + 배달 최적화 캐시 삭제'){
    Stop-Service wuauserv,bits -Force
    Wipe 'C:\Windows\SoftwareDistribution\Download'
    Delete-DeliveryOptimizationCache -Force
    Start-Service wuauserv,bits; "  완료" }

  if(Ask '업데이트 구성요소 정리(DISM /StartComponentCleanup, 5~15분 소요, 이전 업데이트 제거 불가해짐)'){
    Dism.exe /Online /Cleanup-Image /StartComponentCleanup }

  if((Test-Path C:\Windows.old) -and (Ask 'Windows.old 삭제 (이전 Windows 로 되돌리기 불가해짐)')){
    takeown /F C:\Windows.old /R /A /D Y | Out-Null
    icacls C:\Windows.old /grant *S-1-5-32-544:F /T /C /Q | Out-Null
    Remove-Item C:\Windows.old -Recurse -Force; "  완료" }

  if(Ask '최대 절전 끄기(powercfg /h off) — hiberfil.sys 삭제, 빠른 시작도 꺼짐'){
    powercfg /h off; "  완료" }

  if(Ask '시스템 복원 지점 용량을 최대 5GB 로 제한'){
    vssadmin resize shadowstorage /for=C: /on=C: /maxsize=5GB }
}

$after = Free
Write-Host ("`n=== 정리 전 {0} GB → 정리 후 {1} GB  (+{2} GB 확보) ===" -f $before,$after,[math]::Round($after-$before,2)) -ForegroundColor Green
