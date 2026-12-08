import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.kcmutils as KCM

KCM.SimpleKCM {
    id: rootConfig

    property alias cfg_showLyrics: showLyricsBox.checked
    property alias cfg_pillWidth: pillWidthSpin.value
    property alias cfg_lyricFontSize: fontSizeSpin.value
    property alias cfg_barWidth: barWidthSpin.value
    property alias cfg_barSpacing: barSpacingSpin.value
    property alias cfg_barColor: colorField.text
    property alias cfg_transparentBg: transparentBgBox.checked
    property alias cfg_wsPort: portSpin.value

    ColorDialog {
        id: barColorDialog
        title: i18n("Select Wave Bar Color")
        selectedColor: colorField.text
        onAccepted: {
            colorField.text = selectedColor.toString()
        }
    }

    Kirigami.FormLayout {
        CheckBox {
            id: showLyricsBox
            Kirigami.FormData.label: i18n("Lyrics:")
            text: i18n("Show synced lyrics to the left of the wave")
        }

        SpinBox {
            id: pillWidthSpin
            Kirigami.FormData.label: i18n("Widget width (px):")
            enabled: showLyricsBox.checked
            from: 180
            to: 640
            stepSize: 10
        }

        SpinBox {
            id: fontSizeSpin
            Kirigami.FormData.label: i18n("Lyric font size (px):")
            enabled: showLyricsBox.checked
            from: 9
            to: 20
        }

        Kirigami.Separator {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: i18n("Visualizer Appearance")
        }

        SpinBox {
            id: barWidthSpin
            Kirigami.FormData.label: i18n("Bar width (px):")
            from: 1
            to: 8
        }

        SpinBox {
            id: barSpacingSpin
            Kirigami.FormData.label: i18n("Bar spacing (px):")
            from: 1
            to: 8
        }

        RowLayout {
            Kirigami.FormData.label: i18n("Bar color:")
            spacing: Kirigami.Units.smallSpacing

            Rectangle {
                implicitWidth: 24
                implicitHeight: 24
                radius: 4
                color: colorField.text
                border.width: 1
                border.color: Kirigami.Theme.disabledTextColor

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: barColorDialog.open()
                }
            }

            TextField {
                id: colorField
                implicitWidth: 110
                placeholderText: "#a4c3ff"
            }

            Button {
                text: i18n("Choose...")
                onClicked: barColorDialog.open()
            }
        }

        CheckBox {
            id: transparentBgBox
            Kirigami.FormData.label: i18n("Background:")
            text: i18n("Transparent (blend with panel)")
        }

        Kirigami.Separator {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: i18n("Backend")
        }

        SpinBox {
            id: portSpin
            Kirigami.FormData.label: i18n("WebSocket port:")
            from: 1024
            to: 65535
        }
    }
}
