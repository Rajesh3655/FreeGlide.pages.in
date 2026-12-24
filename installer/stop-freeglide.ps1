[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ExecutablePath
)

$ErrorActionPreference = 'Stop'

try {
    $targetPath = [System.IO.Path]::GetFullPath($ExecutablePath)
    $processFilter = "Name = 'Freeglide.exe'"

    $matchingProcesses = @(
        Get-CimInstance -ClassName Win32_Process -Filter $processFilter |
            Where-Object {
                $_.ExecutablePath -and
                [string]::Equals(
                    [System.IO.Path]::GetFullPath($_.ExecutablePath),
                    $targetPath,
                    [System.StringComparison]::OrdinalIgnoreCase
                )
            }
    )

    foreach ($process in $matchingProcesses) {
        Stop-Process -Id $process.ProcessId -Force
    }

    $deadline = [DateTime]::UtcNow.AddSeconds(10)
    do {
        $remainingProcesses = @(
            Get-CimInstance -ClassName Win32_Process -Filter $processFilter |
                Where-Object {
                    $_.ExecutablePath -and
                    [string]::Equals(
                        [System.IO.Path]::GetFullPath($_.ExecutablePath),
                        $targetPath,
                        [System.StringComparison]::OrdinalIgnoreCase
                    )
                }
        )

        if ($remainingProcesses.Count -eq 0) {
            exit 0
        }

        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $deadline)

    exit 2
}
catch {
    exit 3
}
