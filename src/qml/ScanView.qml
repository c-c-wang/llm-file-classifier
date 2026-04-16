import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import QtQuick.Dialogs

Item {
    id: root
    signal stepCompleted()

    // ── Palette (inherits from parent context) ────────────────────────────────
    readonly property color bg:       "#1e1f26"
    readonly property color bgCard:   "#2d2e3b"
    readonly property color bgPanel:  "#252630"
    readonly property color accent:   "#5b8cff"
    readonly property color textPrim: "#e8e9f0"
    readonly property color textSec:  "#8a8da8"
    readonly property color divider:  "#373848"

    // ── State ─────────────────────────────────────────────────────────────────
    property string selectedDir: ""
    property bool   scanning:    false
    property bool   scanDone:    false
    property string currentFile: ""
    property real   scanProgress: 0.0
    property int    fileCount:   0

    // ── Backend connections ───────────────────────────────────────────────────
    Connections {
        target: backend

        function onScanProgressUpdated(progress, filePath) {
            root.scanProgress = progress
            root.currentFile  = filePath
        }
        function onScanCompleted(count) {
            root.scanning    = false
            root.scanDone    = true
            root.fileCount   = count
            root.scanProgress = 1.0
        }
        function onScanError(message) {
            root.scanning = false
            errorText.text = message
        }
    }

    // ── Folder dialog ─────────────────────────────────────────────────────────
    FolderDialog {
        id: folderDialog
        title: "选择要扫描的目录"
        onAccepted: {
            root.selectedDir = folderDialog.selectedFolder.toString().replace("file:///", "")
            root.scanDone    = false
            root.fileCount   = 0
            fileListModel.clear()
        }
    }

    // ── File list model ───────────────────────────────────────────────────────
    ListModel { id: fileListModel }

    Connections {
        target: backend
        function onFileFound(path, mimeType, size) {
            fileListModel.append({ filePath: path, mime: mimeType, fileSize: size })
        }
    }

    // ── UI ────────────────────────────────────────────────────────────────────
    ColumnLayout {
        anchors { fill: parent; margins: 28 }
        spacing: 18

        // Header
        Text {
            text: "第 1 步 — 扫描文件"
            font { pixelSize: 22; bold: true }
            color: textPrim
        }

        Text {
            text: "选择一个目录，扫描其中所有文件以备分类。"
            font.pixelSize: 13
            color: textSec
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        // Directory selector card
        Rectangle {
            Layout.fillWidth: true
            height: 70
            radius: 10
            color: bgCard
            border.color: divider
            border.width: 1

            RowLayout {
                anchors { fill: parent; leftMargin: 16; rightMargin: 16 }
                spacing: 12

                Text {
                    text: root.selectedDir !== "" ? root.selectedDir : "未选择目录"
                    font.pixelSize: 13
                    color: root.selectedDir !== "" ? textPrim : textSec
                    elide: Text.ElideMiddle
                    Layout.fillWidth: true
                }

                Button {
                    text: "选择目录"
                    implicitHeight: 36
                    implicitWidth: 100
                    enabled: !root.scanning
                    onClicked: folderDialog.open()
                    contentItem: Text {
                        text: parent.text
                        font.pixelSize: 13
                        color: parent.enabled ? "#ffffff" : root.textSec
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    background: Rectangle {
                        radius: 7
                        color: parent.enabled
                               ? (parent.hovered ? Qt.lighter(root.accent, 1.15) : root.accent)
                               : root.bgPanel
                    }
                }
            }
        }

        // Scan button + progress
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 10

            Button {
                id: scanBtn
                text: root.scanning ? "扫描中…" : "开始扫描"
                implicitHeight: 40
                implicitWidth: 140
                enabled: root.selectedDir !== "" && !root.scanning
                onClicked: {
                    fileListModel.clear()
                    root.scanDone     = false
                    root.scanning     = true
                    root.scanProgress = 0.0
                    root.currentFile  = ""
                    errorText.text    = ""
                    backend.startScan(root.selectedDir)
                }
                contentItem: Text {
                    text: parent.text
                    font.pixelSize: 14
                    color: parent.enabled ? "#ffffff" : root.textSec
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 8
                    color: parent.enabled
                           ? (parent.hovered ? Qt.lighter(root.accent, 1.15) : root.accent)
                           : root.bgPanel
                }
            }

            // Progress bar
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 5
                visible: root.scanning || root.scanDone

                ProgressBar {
                    id: scanProgressBar
                    Layout.fillWidth: true
                    from: 0; to: 1
                    value: root.scanProgress
                    background: Rectangle { radius: 4; color: root.bgCard }
                    contentItem: Item {
                        Rectangle {
                            width: parent.width * scanProgressBar.visualPosition
                            height: parent.height
                            radius: 4
                            color: root.accent
                        }
                    }
                }

                Text {
                    text: root.currentFile !== "" ? "正在处理: " + root.currentFile : ""
                    font.pixelSize: 11
                    color: textSec
                    elide: Text.ElideLeft
                    Layout.fillWidth: true
                }
            }

            // Error text
            Text {
                id: errorText
                text: ""
                font.pixelSize: 12
                color: "#ff6b6b"
                visible: text !== ""
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        // Results section
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8
            visible: fileListModel.count > 0

            // Summary row
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Text {
                    text: "扫描结果"
                    font { pixelSize: 15; bold: true }
                    color: textPrim
                }
                Rectangle {
                    width: countBadge.implicitWidth + 16
                    height: 22
                    radius: 11
                    color: Qt.rgba(91/255, 140/255, 255/255, 0.2)
                    Text {
                        id: countBadge
                        anchors.centerIn: parent
                        text: fileListModel.count + " 个文件"
                        font.pixelSize: 11
                        color: root.accent
                    }
                }
                Item { Layout.fillWidth: true }
            }

            // Table header
            Rectangle {
                Layout.fillWidth: true
                height: 32
                radius: 6
                color: bgPanel

                RowLayout {
                    anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                    spacing: 0
                    Text { text: "文件路径";   font.pixelSize: 12; color: textSec; Layout.fillWidth: true; Layout.preferredWidth: 3 }
                    Text { text: "MIME 类型"; font.pixelSize: 12; color: textSec; Layout.fillWidth: true; Layout.preferredWidth: 2 }
                    Text { text: "大小";      font.pixelSize: 12; color: textSec; width: 80; horizontalAlignment: Text.AlignRight }
                }
            }

            // File list
            ListView {
                id: fileList
                Layout.fillWidth: true
                Layout.fillHeight: true
                model: fileListModel
                clip: true
                spacing: 2

                ScrollBar.vertical: ScrollBar {
                    policy: ScrollBar.AsNeeded
                }

                delegate: Rectangle {
                    width: fileList.width
                    height: 34
                    radius: 6
                    color: index % 2 === 0 ? bgCard : "transparent"

                    RowLayout {
                        anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                        spacing: 0
                        Text {
                            text: model.filePath
                            font.pixelSize: 12
                            color: textPrim
                            elide: Text.ElideLeft
                            Layout.fillWidth: true
                            Layout.preferredWidth: 3
                        }
                        Text {
                            text: model.mime
                            font.pixelSize: 12
                            color: textSec
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                            Layout.preferredWidth: 2
                        }
                        Text {
                            text: formatSize(model.fileSize)
                            font.pixelSize: 12
                            color: textSec
                            width: 80
                            horizontalAlignment: Text.AlignRight
                        }
                    }
                }
            }
        }

        // Placeholder when nothing scanned yet
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: fileListModel.count === 0 && !root.scanning

            Column {
                anchors.centerIn: parent
                spacing: 10
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: "📂"; font.pixelSize: 48; color: textSec }
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: "选择目录并开始扫描"; font.pixelSize: 14; color: textSec }
            }
        }

        // Bottom action row
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Item { Layout.fillWidth: true }
            Button {
                text: "下一步 →"
                implicitHeight: 40
                implicitWidth: 120
                enabled: root.scanDone && fileListModel.count > 0
                onClicked: root.stepCompleted()
                contentItem: Text {
                    text: parent.text
                    font.pixelSize: 14
                    color: parent.enabled ? "#ffffff" : root.textSec
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 8
                    color: parent.enabled
                           ? (parent.hovered ? Qt.lighter(root.accent, 1.15) : root.accent)
                           : root.bgPanel
                }
            }
        }
    }

    function formatSize(bytes) {
        if (bytes < 1024)       return bytes + " B"
        if (bytes < 1048576)    return (bytes / 1024).toFixed(1) + " KB"
        if (bytes < 1073741824) return (bytes / 1048576).toFixed(1) + " MB"
        return (bytes / 1073741824).toFixed(2) + " GB"
    }
}
