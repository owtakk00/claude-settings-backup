<#
.SYNOPSIS
    claude-settings-backup をタスクスケジューラに登録する(登録し直すときは上書きする)。

.DESCRIPTION
    毎日決まった時刻と、ログオン時にバックアップを実行する。
    - 決まった時刻に PC が動いていなかったときは、次に起動したあとで実行する
    - ログオン時は、Google Drive (G:) がつながるのを待つために少し遅らせる
    - コンソール窓を出さないよう、uvw.exe と GUI 用の入口から実行する
    Windows PowerShell 5.1 でも PowerShell 7 でも動く。

.PARAMETER TaskName
    タスクの名前。

.PARAMETER DailyAt
    毎日実行する時刻(HH:mm)。

.PARAMETER LogonDelayMinutes
    ログオンしてから実行するまでに待つ分数。

.EXAMPLE
    .\scripts\register_task.ps1
    .\scripts\register_task.ps1 -DailyAt 21:00
#>
[CmdletBinding()]
param(
    [string]$TaskName = 'ClaudeSettingsBackup',
    [string]$DailyAt = '12:00',
    [int]$LogonDelayMinutes = 5
)

$ErrorActionPreference = 'Stop'

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$config = Join-Path $repo 'config.toml'
if (-not (Test-Path $config)) {
    throw "設定ファイルが見つかりません: $config"
}

$uvwCommand = Get-Command 'uvw.exe' -ErrorAction SilentlyContinue
if ($uvwCommand) {
    $uvw = $uvwCommand.Source
} else {
    $uvw = Join-Path $env:USERPROFILE '.local\bin\uvw.exe'
}
if (-not (Test-Path $uvw)) {
    throw "uvw.exe が見つかりません: $uvw (uv を入れてください)"
}

$user = "$env:USERDOMAIN\$env:USERNAME"
$arguments = "run --project `"$repo`" claude-settings-backup-gui --config `"$config`""

$action = New-ScheduledTaskAction -Execute $uvw -Argument $arguments -WorkingDirectory $repo

$dailyTrigger = New-ScheduledTaskTrigger -Daily -At $DailyAt
$logonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$logonTrigger.Delay = "PT${LogonDelayMinutes}M"

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

# G: はログオンしたユーザーごとにつながるドライブなので、ログオン中だけ実行する
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

$task = Register-ScheduledTask `
    -TaskName $TaskName `
    -Description '~/.claude の自分で作った設定を zip にバックアップする (claude-settings-backup)' `
    -Action $action `
    -Trigger @($dailyTrigger, $logonTrigger) `
    -Settings $settings `
    -Principal $principal `
    -Force

Write-Host "登録しました: $($task.TaskName)"
Write-Host "  実行するもの: $uvw $arguments"
Write-Host "  毎日 $DailyAt と、ログオンの $LogonDelayMinutes 分後"
Write-Host "すぐに試すには: Start-ScheduledTask -TaskName $TaskName"
