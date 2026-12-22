/*
    OKULIX Kilit — lock screen. Runs inside KDE's screen locker (kscreenlocker_greet), which stays in charge
    of security; the screen itself is the shared /usr/share/okulix/qml/KilitArayuz.qml.
    SPDX-License-Identifier: GPL-2.0-or-later
*/

import QtQuick
import "file:///usr/share/okulix/qml"

Item {
    id: root
    property bool debug: false
    property string notification
    signal clearPassword()
    signal notificationRepeated()
    property bool viewVisible: false
    property bool suspendToRamSupported: false
    property bool suspendToDiskSupported: false
    signal suspendToDisk()
    signal suspendToRam()
    implicitWidth: 1280
    implicitHeight: 800

    property bool soruyor: false
    property string bekleyen: ""

    function gonder(token) {
        if (soruyor) {
            soruyor = false;
            authenticator.respond(token);
        } else {
            bekleyen = token;
            authenticator.startAuthenticating();
        }
    }

    KilitArayuz {
        id: ui
        anchors.fill: parent
        girisEkrani: false
        onIstek: (kind, user, token) => root.gonder(token)
        onZamanAsimi: { root.bekleyen = ""; root.soruyor = false; authenticator.startAuthenticating(); }
    }
    Connections {
        target: authenticator
        function onPromptForSecretChanged(msg) {
            root.soruyor = true;
            if (root.bekleyen !== "") {
                var t = root.bekleyen;
                root.bekleyen = "";
                root.gonder(t);
            }
        }
        function onFailed(kind) {
            if (kind !== 0) return;
            root.soruyor = false;
            ui.basarisiz("");
            grace.restart();
        }
        function onSucceeded() { Qt.quit(); }
    }
    Connections { target: root; function onClearPassword() { ui.temizle(); } }
    Timer { id: grace; interval: 3000; onTriggered: authenticator.startAuthenticating() }
    Component.onCompleted: authenticator.startAuthenticating()
}
