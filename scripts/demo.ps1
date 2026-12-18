# Run from the repository root after starting the native stack.
param(
    [ValidateSet("owner_a","admin_a","both","juniper","meridian","unassigned","client","owner_b","cedar")]
    [string]$Account
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$store = Join-Path $root "data\demo.dpapi"
$python = Join-Path $root ".venv\Scripts\python.exe"
if ($env:OS -ne "Windows_NT" -or !(Test-Path -LiteralPath $python)) {
    throw "Use this helper with the Windows quickstart."
}
Add-Type -AssemblyName System.Security
$scope = [Security.Cryptography.DataProtectionScope]::CurrentUser
$utf8 = [Text.Encoding]::UTF8

function New-PracticeRandomHex([int]$length) {
    $bytes = New-Object byte[] $length
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return [BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
}

if (!(Test-Path -LiteralPath $store)) {
    if ($Account) { throw "Run setup first." }
    $record = @{}
    foreach ($key in "owner_a","admin_a","both","juniper","meridian","unassigned","client","owner_b","cedar") {
        $record[$key] = @{username = New-PracticeRandomHex 10; password = New-PracticeRandomHex 24}
    }
    $bytes = $utf8.GetBytes(($record | ConvertTo-Json -Compress))
    $sealed = [Security.Cryptography.ProtectedData]::Protect($bytes, $null, $scope)
    $file = [IO.File]::Open($store, [IO.FileMode]::CreateNew)
    try { $file.Write($sealed, 0, $sealed.Length) } finally { $file.Dispose() }
}
$payload = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($store), $null, $scope)
if ($Account) {
    # Display to the local Windows user only. Never write either value to the console.
    Add-Type -AssemblyName System.Windows.Forms
    $login = ($utf8.GetString($payload) | ConvertFrom-Json).$Account
    $dialog = New-Object Windows.Forms.Form
    $dialog.Text = "Private demo access - $Account"
    $dialog.Width = 500
    $dialog.Height = 220
    $dialog.StartPosition = "CenterScreen"
    $dialog.MaximizeBox = $false
    $dialog.MinimizeBox = $false
    foreach ($field in "username","password") {
        $top = if ($field -eq "username") { 12 } else { 76 }
        $label = New-Object Windows.Forms.Label
        $label.SetBounds(16, $top, 425, 20)
        $label.Text = $field
        $box = New-Object Windows.Forms.TextBox
        $box.SetBounds(16, ($top+22), 440, 26)
        $box.UseSystemPasswordChar = ($field -eq "password")
        $box.ReadOnly = $true
        $box.Text = $login.$field
        $dialog.Controls.AddRange(@($label, $box))
    }
    $show = New-Object Windows.Forms.CheckBox
    $show.Text = "Show password"
    $show.SetBounds(16, 135, 220, 24)
    $show.Add_CheckedChanged({ $box.UseSystemPasswordChar = !$show.Checked })
    $dialog.Controls.Add($show)
    try { [void]$dialog.ShowDialog() } finally { $dialog.Dispose() }
} else {
    $process = New-Object Diagnostics.Process
    $process.StartInfo.FileName = $python
    $process.StartInfo.WorkingDirectory = $root
    $process.StartInfo.Arguments = "app\manage.py setup_demo"
    $process.StartInfo.UseShellExecute = $false
    $process.StartInfo.RedirectStandardInput = $true
    [void]$process.Start()
    try {
        $process.StandardInput.BaseStream.Write($payload, 0, $payload.Length)
        $process.StandardInput.Close()
        $process.WaitForExit()
        if ($process.ExitCode -ne 0) { throw "Demo setup failed." }
    } finally { $process.Dispose() }
}
