import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

ApplicationWindow {
    id: root
    visible: true
    width: 1000
    height: 700
    minimumWidth: 800
    minimumHeight: 580
    title: "LLM 文件分类系统"

    // ── Palette ──────────────────────────────────────────────────────────────
    readonly property color bg:        "#1e1f26"
    readonly property color bgPanel:   "#252630"
    readonly property color bgCard:    "#2d2e3b"
    readonly property color accent:    "#5b8cff"
    readonly property color textPrim:  "#e8e9f0"
    readonly property color textSec:   "#8a8da8"
    readonly property color divider:   "#373848"

    // ── Workflow state ────────────────────────────────────────────────────────
    // status values: "not_started" | "in_progress" | "completed"
    property var stepStatuses: ["in_progress", "not_started", "not_started", "not_started"]
    property int currentStep: 0   // 0-based index

    function goToStep(index) {
        if (!stepEnabled(index)) return
        // Mark current as completed if moving forward
        if (index > currentStep) {
            var updated = stepStatuses.slice()
            updated[currentStep] = "completed"
            updated[index]       = "in_progress"
            stepStatuses = updated
        } else {
            var updated2 = stepStatuses.slice()
            updated2[index] = "in_progress"
            stepStatuses = updated2
        }
        currentStep = index
        stack.currentIndex = index
    }

    function stepEnabled(index) {
        if (index === 0) return true
        return stepStatuses[index - 1] === "completed" || stepStatuses[index] !== "not_started"
    }

    function advanceStep() {
        if (currentStep < 3) goToStep(currentStep + 1)
    }

    color: bg

    // ── Backend connections ──────────────────────────────────────────────────
    Connections {
        target: backend

        function onScanCompleted(fileCount) {
            var s = root.stepStatuses.slice()
            s[0] = "completed"
            root.stepStatuses = s
        }
        function onClassifyCompleted() {
            var s = root.stepStatuses.slice()
            s[1] = "completed"
            root.stepStatuses = s
        }
        function onAssignCompleted() {
            var s = root.stepStatuses.slice()
            s[2] = "completed"
            root.stepStatuses = s
        }
        function onApplyCompleted(total, success, failed) {
            var s = root.stepStatuses.slice()
            s[3] = "completed"
            root.stepStatuses = s
        }
    }

    // ── Layout ───────────────────────────────────────────────────────────────
    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // Top bar
        Rectangle {
            Layout.fillWidth: true
            height: 54
            color: bgPanel
            z: 10

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: divider
            }

            RowLayout {
                anchors { fill: parent; leftMargin: 20; rightMargin: 16 }
                spacing: 10

                Text {
                    text: "LLM 文件分类系统"
                    font { pixelSize: 18; bold: true }
                    color: textPrim
                }

                Item { Layout.fillWidth: true }

                ToolButton {
                    id: settingsBtn
                    text: "⚙"
                    font.pixelSize: 20
                    implicitWidth: 38
                    implicitHeight: 38
                    contentItem: Text {
                        text: settingsBtn.text
                        font: settingsBtn.font
                        color: settingsBtn.hovered ? root.accent : root.textSec
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    background: Rectangle {
                        radius: 6
                        color: settingsBtn.hovered ? Qt.rgba(91/255, 140/255, 255/255, 0.15) : "transparent"
                    }
                    onClicked: configPanel.open()
                    ToolTip.visible: hovered
                    ToolTip.text: "设置"
                    ToolTip.delay: 500
                }
            }
        }

        // Body row
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // Sidebar
            Rectangle {
                Layout.fillHeight: true
                width: 188
                color: bgPanel

                Rectangle {
                    anchors { top: parent.top; bottom: parent.bottom; right: parent.right }
                    width: 1
                    color: divider
                }

                ColumnLayout {
                    anchors { fill: parent; margins: 14; topMargin: 22 }
                    spacing: 6

                    Repeater {
                        model: [
                            { num: 1, name: "扫描文件" },
                            { num: 2, name: "分类设置" },
                            { num: 3, name: "分配确认" },
                            { num: 4, name: "执行操作" }
                        ]
                        delegate: StepButton {
                            Layout.fillWidth: true
                            stepNumber: modelData.num
                            stepName:   modelData.name
                            status:     root.stepStatuses[index]
                            enabled:    root.stepEnabled(index)
                            active:     root.currentStep === index
                            onClicked:  root.goToStep(index)
                        }
                    }

                    Item { Layout.fillHeight: true }
                }
            }

            // Content area
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: bg

                StackLayout {
                    id: stack
                    anchors { fill: parent; margins: 0 }
                    currentIndex: root.currentStep

                    ScanView     { onStepCompleted: root.advanceStep() }
                    ClassifyView { onStepCompleted: root.advanceStep() }
                    AssignView   { onStepCompleted: root.advanceStep() }
                    ApplyView    { }
                }
            }
        }
    }

    // ── Config Panel ─────────────────────────────────────────────────────────
    ConfigPanel {
        id: configPanel
    }
}
