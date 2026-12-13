param([Parameter(Mandatory = $true)][string]$Text)

try {
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
    [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null

    $esc = [System.Security.SecurityElement]::Escape($Text)
    $parts = $esc -split "`n" | Where-Object { $_.Trim() -ne "" }
    $body = ($parts | Select-Object -First 6 | ForEach-Object { "<text>$($_.Trim())</text>" }) -join ""
    $xml = "<toast><visual><binding template=`"ToastGeneric`"><text>工作现场重建</text>$body</binding></visual></toast>"

    $doc = New-Object Windows.Data.Xml.Dom.XmlDocument
    $doc.LoadXml($xml)
    $toast = New-Object Windows.UI.Notifications.ToastNotification $doc
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("work-context-rebuild").Show($toast)
} catch {
    Write-Error $_
    exit 1
}
