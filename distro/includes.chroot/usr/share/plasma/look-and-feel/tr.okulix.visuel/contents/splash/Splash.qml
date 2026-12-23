// Copyright (C) 2026 Rüzgar Cengiz
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick

Rectangle {
    id: root
    property int stage
    gradient: Gradient {
        GradientStop { position: 0.0; color: "#f8fbf9" }
        GradientStop { position: 1.0; color: "#e1efe8" }
    }

    Image {
        id: logo
        source: "images/logo.png"
        width: Math.round(Math.min(root.width, root.height) * 0.16)
        height: width
        fillMode: Image.PreserveAspectFit
        smooth: true
        anchors.centerIn: parent
        anchors.verticalCenterOffset: -40
        opacity: 0
        OpacityAnimator on opacity { from: 0; to: 1; duration: 700; easing.type: Easing.OutCubic }
    }

    Text {
        id: title
        text: "OKULIX"
        color: "#0b5e42"
        font.pixelSize: Math.round(logo.width * 0.26)
        font.weight: Font.Bold
        font.letterSpacing: 2
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: logo.bottom
        anchors.topMargin: 22
    }

    Text {
        text: Qt.locale().name.indexOf("en") === 0 ? "Getting your desktop ready…" : "Masaüstünüz hazırlanıyor…"
        color: "#66766e"
        font.pixelSize: Math.round(title.font.pixelSize * 0.5)
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: title.bottom
        anchors.topMargin: 10
    }

    Rectangle {
        id: track
        width: 240; height: 6; radius: 3
        color: "#d3e2da"
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.height * 0.14
        Rectangle {
            height: parent.height; radius: 3
            color: "#0f7a55"
            width: parent.width * Math.min(1, root.stage / 6)
            Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
        }
    }
}
