import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Popup {
    id: root
    anchors.centerIn: parent
    width: 480
    height: 420
    modal: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    readonly property color bgCard:   "#2d2e3b"
    readonly property color accent:   "#5b8cff"
    readonly property color textPrim: "#e8e9f0"
    readonly property color textSec:  "#8a8da8"
    readonly property color divider:  "#373848"
    readonly property color success:  "#4caf84"
    readonly property color danger:   "#e05555"

    property bool isTesting: false
    property string testResult: ""
    property bool testSuccess: false

    Connections {
        target: backend

        function onConnectionTestResult(ok, msg) {
            root.isTesting = false
            root.testSuccess = ok
            root.testResult = msg
        }
    }

    background: Rectangle {
        color: bgCard
        radius: 12
        border.color: root.divider
        border.width: 1
    }

    onOpened: {
        var json = backend.loadConfig()
        try {
            var cfg = JSON.parse(json)
            urlField.text = cfg.base_url || ""
            keyField.text = cfg.api_key || ""
            textModelField.text = cfg.text_model || ""
            visionModelField.text = cfg.vision_model || ""
        } catch(e) {}
        root.testResult = ""
    }

    contentItem: ColumnLayout {
        anchors { fill: parent; margins: 24 }
        spacing: 16

        Text {
            text: "API 配置"
            font { pixelSize: 18; bold: true }
            color: textPrim
        }

        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 12
            rowSpacing: 12

            Text { text: "API URL"; font.pixelSize: 13; color: textSec }
            TextField {
                id: urlField
                Layout.fillWidth: true
                placeholderText: "https://api.siliconflow.cn/v1"
                color: textPrim
                font.pixelSize: 13
                background: Rectangle { radius: 6; color: "#1e1f26"; border.color: root.divider; border.width: 1 }
            }

            Text { text: "API Key"; font.pixelSize: 13; color: textSec }
            TextField {
                id: keyField
                Layout.fillWidth: true
                echoMode: TextInput.Password
                placeholderText: "sk-..."
                color: textPrim
                font.pixelSize: 13
                background: Rectangle { radius: 6; color: "#1e1f26"; border.color: root.divider; border.width: 1 }
            }

            Text { text: "文本模型"; font.pixelSize: 13; color: textSec }
            TextField {
                id: textModelField
                Layout.fillWidth: true
                placeholderText: "deepseek-ai/DeepSeek-V3.2"
                color: textPrim
                font.pixelSize: 13
                background: Rectangle { radius: 6; color: "#1e1f26"; border.color: root.divider; border.width: 1 }
            }

            Text { text: "视觉模型"; font.pixelSize: 13; color: textSec }
            TextField {
                id: visionModelField
                Layout.fillWidth: true
                placeholderText: "zai-org/GLM-4.6V"
                color: textPrim
                font.pixelSize: 13
                background: Rectangle { radius: 6; color: "#1e1f26"; border.color: root.divider; border.width: 1 }
            }
        }

        // Test connection row
        RowLayout {
            spacing: 12

            Button {
                text: root.isTesting ? "测试中..." : "测试连接"
                enabled: !root.isTesting
                onClicked: {
                    root.isTesting = true
                    root.testResult = ""
                    // Save first so service uses new config
                    var cfg = JSON.stringify({
                        base_url: urlField.text,
                        api_key: keyField.text,
                        text_model: textModelField.text,
                        vision_model: visionModelField.text
                    })
                    backend.saveConfig(cfg)
                    backend.testConnection()
                }
                contentItem: Text { text: parent.text; font.pixelSize: 13; color: root.textPrim; horizontalAlignment: Text.AlignHCenter }
                background: Rectangle { implicitHeight: 34; radius: 6; color: parent.hovered ? Qt.darker(root.bgCard, 1.2) : "#1e1f26"; border.color: root.divider; border.width: 1 }
            }

            Text {
                text: root.testResult
                font.pixelSize: 12
                color: root.testSuccess ? root.success : root.danger
                visible: root.testResult !== ""
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }

        Item { Layout.fillHeight: true }

        // Action buttons
        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            Item { Layout.fillWidth: true }

            Button {
                text: "取消"
                onClicked: root.close()
                contentItem: Text { text: parent.text; font.pixelSize: 14; color: root.textSec; horizontalAlignment: Text.AlignHCenter }
                background: Rectangle { implicitWidth: 80; implicitHeight: 38; radius: 8; color: parent.hovered ? Qt.rgba(255,255,255,0.06) : "transparent"; border.color: root.divider; border.width: 1 }
            }

            Button {
                text: "保存"
                onClicked: {
                    var cfg = JSON.stringify({
                        base_url: urlField.text,
                        api_key: keyField.text,
                        text_model: textModelField.text,
                        vision_model: visionModelField.text
                    })
                    backend.saveConfig(cfg)
                    root.close()
                }
                contentItem: Text {
                    text: parent.text
                    font { pixelSize: 14; bold: true }
                    color: "#ffffff"
                    horizontalAlignment: Text.AlignHCenter
                }
                background: Rectangle { implicitWidth: 80; implicitHeight: 38; radius: 8; color: parent.hovered ? Qt.darker(root.accent, 1.1) : root.accent }
            }
        }
    }
}
