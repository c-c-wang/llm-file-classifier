import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: root

    readonly property color bg:       "#1e1f26"
    readonly property color bgCard:   "#2d2e3b"
    readonly property color accent:   "#5b8cff"
    readonly property color textPrim: "#e8e9f0"
    readonly property color textSec:  "#8a8da8"
    readonly property color divider:  "#373848"
    readonly property color success:  "#4caf84"
    readonly property color danger:   "#e05555"

    property var previewData: []
    property bool isApplying: false
    property bool isComplete: false
    property int applyTotal: 0
    property int applySuccess: 0
    property int applyFailed: 0
    property string applyMode: "move"
    property var logEntries: []

    Connections {
        target: backend

        function onApplyProgressChanged(current, total) {
            root.applyTotal = total
            root.applySuccess = current
        }

        function onApplyCompleted(resultJson) {
            root.isApplying = false
            root.isComplete = true
            try {
                var data = JSON.parse(resultJson)
                root.applyTotal = data.total || 0
                root.applySuccess = data.success || 0
                root.applyFailed = data.failed || 0
                root.logEntries = data.results || []
            } catch(e) {}
        }

        function onApplyError(msg) {
            root.isApplying = false
            errorText.text = msg
            errorText.visible = true
        }
    }

    ColumnLayout {
        anchors { fill: parent; margins: 24 }
        spacing: 16

        // Title
        Text {
            text: "Step 4: 执行操作"
            font { pixelSize: 20; bold: true }
            color: textPrim
        }

        // Mode selector
        RowLayout {
            spacing: 16

            Text { text: "操作方式："; font.pixelSize: 14; color: textSec }

            ButtonGroup { id: modeGroup }

            Repeater {
                model: [
                    { value: "move",    label: "移动" },
                    { value: "copy",    label: "复制" },
                    { value: "symlink", label: "符号链接" }
                ]
                delegate: RadioButton {
                    text: modelData.label
                    ButtonGroup.group: modeGroup
                    checked: modelData.value === root.applyMode
                    onCheckedChanged: if (checked) root.applyMode = modelData.value

                    contentItem: Text {
                        text: parent.text
                        font.pixelSize: 14
                        color: parent.checked ? root.accent : root.textSec
                        leftPadding: parent.indicator.width + 6
                        verticalAlignment: Text.AlignVCenter
                    }
                    indicator: Rectangle {
                        implicitWidth: 18; implicitHeight: 18
                        x: 0; y: (parent.height - height) / 2
                        radius: 9
                        border.color: parent.checked ? root.accent : root.divider
                        border.width: 2
                        color: "transparent"
                        Rectangle {
                            anchors.centerIn: parent
                            width: 8; height: 8; radius: 4
                            color: root.accent
                            visible: parent.parent.checked
                        }
                    }
                }
            }
        }

        // Preview button
        Button {
            text: "刷新预览"
            enabled: !root.isApplying
            onClicked: {
                var json = backend.getApplyPreview()
                try {
                    root.previewData = JSON.parse(json)
                } catch(e) {
                    root.previewData = []
                }
            }
            contentItem: Text { text: parent.text; font.pixelSize: 13; color: root.textPrim; horizontalAlignment: Text.AlignHCenter }
            background: Rectangle { radius: 6; color: parent.hovered ? Qt.darker(root.bgCard, 1.1) : root.bgCard }
        }

        // Preview list
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: bgCard
            radius: 8

            ColumnLayout {
                anchors { fill: parent; margins: 1 }
                spacing: 0

                // Header
                Rectangle {
                    Layout.fillWidth: true
                    height: 36
                    color: Qt.darker(root.bgCard, 1.15)
                    radius: 8

                    RowLayout {
                        anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
                        Text {
                            Layout.preferredWidth: 300
                            text: "源文件"
                            font { pixelSize: 12; bold: true }
                            color: root.textSec
                        }
                        Text { Layout.preferredWidth: 40;  text: "→"; font.pixelSize: 12; color: root.textSec; horizontalAlignment: Text.AlignHCenter }
                        Text {
                            Layout.fillWidth: true
                            text: "目标路径"
                            font { pixelSize: 12; bold: true }
                            color: root.textSec
                        }
                    }
                }

                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.isComplete ? root.logEntries : root.previewData

                    delegate: Rectangle {
                        width: ListView.view.width
                        height: 32
                        color: index % 2 === 0 ? "transparent" : Qt.rgba(255, 255, 255, 0.02)

                        RowLayout {
                            anchors { fill: parent; leftMargin: 14; rightMargin: 14 }

                            Text {
                                Layout.preferredWidth: 300
                                text: modelData.source || modelData.file_path || ""
                                font.pixelSize: 12
                                color: root.textPrim
                                elide: Text.ElideMiddle
                            }
                            Text {
                                Layout.preferredWidth: 40
                                text: "→"
                                font.pixelSize: 12
                                color: root.textSec
                                horizontalAlignment: Text.AlignHCenter
                            }
                            Text {
                                Layout.fillWidth: true
                                text: modelData.destination || modelData.category || ""
                                font.pixelSize: 12
                                color: root.textPrim
                                elide: Text.ElideMiddle
                            }
                            // Status icon for log entries
                            Text {
                                visible: root.isComplete
                                text: (modelData.status === "success") ? "✓" : "✗"
                                font.pixelSize: 14
                                color: (modelData.status === "success") ? root.success : root.danger
                            }
                        }
                    }
                }
            }
        }

        // Error text
        Text {
            id: errorText
            visible: false
            color: danger
            font.pixelSize: 13
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        // Summary (shown after completion)
        Rectangle {
            Layout.fillWidth: true
            height: 50
            radius: 8
            color: bgCard
            visible: root.isComplete

            RowLayout {
                anchors.centerIn: parent
                spacing: 24

                Text { text: "总计: " + root.applyTotal; font.pixelSize: 14; color: textPrim }
                Text { text: "成功: " + root.applySuccess; font.pixelSize: 14; color: success }
                Text { text: "失败: " + root.applyFailed; font.pixelSize: 14; color: root.applyFailed > 0 ? danger : textSec }
            }
        }

        // Action buttons
        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            Item { Layout.fillWidth: true }

            Button {
                text: root.isApplying ? "执行中..." : "执行"
                enabled: !root.isApplying && !root.isComplete
                onClicked: confirmDialog.open()

                contentItem: Text {
                    text: parent.text
                    font { pixelSize: 14; bold: true }
                    color: "#ffffff"
                    horizontalAlignment: Text.AlignHCenter
                }
                background: Rectangle {
                    implicitWidth: 120; implicitHeight: 40
                    radius: 8
                    color: parent.enabled ? (parent.hovered ? Qt.darker(root.accent, 1.1) : root.accent) : root.divider
                }
            }
        }
    }

    // Confirmation dialog
    Dialog {
        id: confirmDialog
        anchors.centerIn: parent
        title: "确认操作"
        modal: true
        standardButtons: Dialog.Ok | Dialog.Cancel

        background: Rectangle { color: root.bgCard; radius: 10; border.color: root.divider; border.width: 1 }
        header: Text {
            text: "确认操作"
            font { pixelSize: 16; bold: true }
            color: root.textPrim
            padding: 16
        }

        contentItem: Text {
            text: "确定要执行" + (root.applyMode === "move" ? "移动" : root.applyMode === "copy" ? "复制" : "符号链接") + "操作吗？\n此操作可能无法撤销。"
            font.pixelSize: 14
            color: root.textPrim
            wrapMode: Text.Wrap
            padding: 16
        }

        onAccepted: {
            root.isApplying = true
            errorText.visible = false
            backend.startApply(root.applyMode)
        }
    }
}
