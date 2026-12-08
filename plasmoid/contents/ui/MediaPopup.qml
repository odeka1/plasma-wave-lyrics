import QtQuick
import QtQuick.Layouts
import org.kde.plasma.components as PlasmaComponents
import org.kde.kirigami as Kirigami

Item {
    id: popupRoot

    required property var widgetRoot

    Layout.minimumWidth: 320
    Layout.preferredWidth: 360
    Layout.minimumHeight: 190
    Layout.preferredHeight: Math.max(195, contentCol.implicitHeight + 28)
    implicitWidth: 360
    implicitHeight: Layout.preferredHeight

    readonly property bool hasTrack: widgetRoot.trackTitle.length > 0 || widgetRoot.playerStatus !== "Stopped"

    function formatTime(sec) {
        var total = Math.max(0, Math.floor(sec))
        var h = Math.floor(total / 3600)
        var m = Math.floor((total % 3600) / 60)
        var s = total % 60
        var mm = h > 0 && m < 10 ? "0" + m : "" + m
        var ss = s < 10 ? "0" + s : "" + s
        return h > 0 ? (h + ":" + mm + ":" + ss) : (mm + ":" + ss)
    }

    ColumnLayout {
        id: emptyState
        anchors.centerIn: parent
        spacing: 8
        visible: !popupRoot.hasTrack

        Kirigami.Icon {
            Layout.alignment: Qt.AlignHCenter
            source: "multimedia-player"
            implicitWidth: 44
            implicitHeight: 44
            opacity: 0.55
        }

        PlasmaComponents.Label {
            Layout.alignment: Qt.AlignHCenter
            text: i18n("No active media player")
            opacity: 0.72
        }
    }

    ColumnLayout {
        id: contentCol
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 14
        spacing: 11
        visible: popupRoot.hasTrack

        RowLayout {
            Layout.fillWidth: true
            spacing: 14

            Item {
                Layout.preferredWidth: 84
                Layout.preferredHeight: 84
                Layout.alignment: Qt.AlignTop

                Rectangle {
                    anchors.fill: parent
                    radius: 10
                    color: Qt.rgba(164 / 255, 195 / 255, 255 / 255, 0.12)
                    visible: coverImg.status !== Image.Ready

                    Kirigami.Icon {
                        anchors.centerIn: parent
                        source: "multimedia-player"
                        implicitWidth: 36
                        implicitHeight: 36
                        opacity: 0.65
                    }
                }

                Kirigami.ShadowedImage {
                    id: coverImg
                    anchors.fill: parent
                    source: popupRoot.widgetRoot.artUrl
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    radius: 10
                    visible: source.toString().length > 0 && status === Image.Ready
                    shadow.size: 10
                    shadow.yOffset: 2
                    shadow.color: Qt.rgba(0, 0, 0, 0.35)
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 3

                Rectangle {
                    visible: popupRoot.widgetRoot.playerName.length > 0
                    radius: 5
                    color: playerHover.hovered
                        ? Qt.rgba(164 / 255, 195 / 255, 255 / 255, 0.22)
                        : Qt.rgba(164 / 255, 195 / 255, 255 / 255, 0.12)
                    implicitWidth: playerRow.implicitWidth + 12
                    implicitHeight: playerRow.implicitHeight + 4

                    RowLayout {
                        id: playerRow
                        anchors.centerIn: parent
                        spacing: 4

                        Kirigami.Icon {
                            source: "music-note-16th"
                            implicitWidth: 12
                            implicitHeight: 12
                        }

                        PlasmaComponents.Label {
                            text: popupRoot.widgetRoot.playerName
                            font.pixelSize: 10
                            font.weight: Font.Medium
                            opacity: 0.9
                        }
                    }

                    HoverHandler {
                        id: playerHover
                        cursorShape: Qt.PointingHandCursor
                    }

                    TapHandler {
                        onTapped: {
                            popupRoot.widgetRoot.sendCmd("raise")
                            popupRoot.widgetRoot.expanded = false
                        }
                    }
                }

                PlasmaComponents.Label {
                    Layout.fillWidth: true
                    text: popupRoot.widgetRoot.trackTitle || i18n("Unknown title")
                    font.pixelSize: 14
                    font.bold: true
                    maximumLineCount: 2
                    wrapMode: Text.WordWrap
                    elide: Text.ElideRight
                }

                PlasmaComponents.Label {
                    Layout.fillWidth: true
                    visible: text.length > 0
                    text: popupRoot.widgetRoot.trackArtist
                    font.pixelSize: 12
                    opacity: 0.8
                    elide: Text.ElideRight
                }

                PlasmaComponents.Label {
                    Layout.fillWidth: true
                    visible: text.length > 0 && text !== popupRoot.widgetRoot.trackTitle
                    text: popupRoot.widgetRoot.albumName
                    font.pixelSize: 11
                    opacity: 0.58
                    elide: Text.ElideRight
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            visible: popupRoot.widgetRoot.lyricText.length > 0
            implicitHeight: lyricPreview.implicitHeight + 10
            radius: 6
            color: Qt.rgba(popupRoot.widgetRoot.accentColor.r, popupRoot.widgetRoot.accentColor.g, popupRoot.widgetRoot.accentColor.b, 0.12)

            PlasmaComponents.Label {
                id: lyricPreview
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                text: "♪  " + popupRoot.widgetRoot.lyricText
                color: popupRoot.widgetRoot.accentColor
                font.pixelSize: 11
                elide: Text.ElideRight
                horizontalAlignment: Text.AlignHCenter
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

            PlasmaComponents.Slider {
                id: seekSlider
                Layout.fillWidth: true
                from: 0
                to: Math.max(1, popupRoot.widgetRoot.durationSec)
                enabled: popupRoot.widgetRoot.canSeek && popupRoot.widgetRoot.durationSec > 0

                Component.onCompleted: value = popupRoot.widgetRoot.positionSec

                Connections {
                    target: popupRoot.widgetRoot
                    function onPositionSecChanged() {
                        if (!seekSlider.pressed) {
                            seekSlider.value = popupRoot.widgetRoot.positionSec
                        }
                    }
                }

                onPressedChanged: {
                    if (!pressed && enabled) {
                        popupRoot.widgetRoot.sendCmd("seek", value)
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true

                PlasmaComponents.Label {
                    text: popupRoot.formatTime(seekSlider.pressed ? seekSlider.value : popupRoot.widgetRoot.positionSec)
                    font.pixelSize: 11
                    opacity: 0.7
                }

                Item { Layout.fillWidth: true }

                PlasmaComponents.Label {
                    text: popupRoot.formatTime(popupRoot.widgetRoot.durationSec)
                    font.pixelSize: 11
                    opacity: 0.7
                }
            }
        }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 10

            PlasmaComponents.ToolButton {
                icon.name: "media-playlist-shuffle"
                checkable: true
                checked: popupRoot.widgetRoot.shuffle
                onClicked: popupRoot.widgetRoot.sendCmd("toggle_shuffle")
            }

            PlasmaComponents.ToolButton {
                icon.name: "media-skip-backward"
                enabled: popupRoot.widgetRoot.canPrev
                icon.width: 22
                icon.height: 22
                onClicked: popupRoot.widgetRoot.sendCmd("prev")
            }

            PlasmaComponents.RoundButton {
                implicitWidth: 42
                implicitHeight: 42
                highlighted: true
                icon.name: popupRoot.widgetRoot.isPlaying ? "media-playback-pause" : "media-playback-start"
                icon.width: 20
                icon.height: 20
                onClicked: popupRoot.widgetRoot.sendCmd("play_pause")
            }

            PlasmaComponents.ToolButton {
                icon.name: "media-skip-forward"
                enabled: popupRoot.widgetRoot.canNext
                icon.width: 22
                icon.height: 22
                onClicked: popupRoot.widgetRoot.sendCmd("next")
            }

            PlasmaComponents.ToolButton {
                icon.name: popupRoot.widgetRoot.loopMode === "Track"
                    ? "media-playlist-repeat-song"
                    : "media-playlist-repeat"
                checkable: true
                checked: popupRoot.widgetRoot.loopMode !== "None"
                onClicked: popupRoot.widgetRoot.sendCmd("cycle_loop")
            }
        }
    }
}
