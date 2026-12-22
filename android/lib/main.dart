// Copyright (C) 2026 Rüzgar Cengiz
// SPDX-License-Identifier: GPL-3.0-or-later

import 'dart:convert';
import 'dart:math';

import 'package:cryptography/cryptography.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:url_launcher/url_launcher.dart';

const green = Color(0xFF0F7A55);
const bg = Color(0xFFF4F7F5);
const store = FlutterSecureStorage();

void main() => runApp(const OkulixApp());

class OkulixApp extends StatelessWidget {
  const OkulixApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'OKULIX Öğretmen',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
          colorSchemeSeed: green,
          useMaterial3: true,
          scaffoldBackgroundColor: bg,
          appBarTheme: const AppBarTheme(centerTitle: false, elevation: 0, scrolledUnderElevation: 0,
              titleTextStyle: TextStyle(fontSize: 21, fontWeight: FontWeight.w800, color: Colors.white)),
          filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)))),
          bottomSheetTheme: const BottomSheetThemeData(backgroundColor: Colors.white, shape: RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28)))),
          dialogTheme: DialogThemeData(backgroundColor: Colors.white, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(26))),
          snackBarTheme: SnackBarThemeData(backgroundColor: const Color(0xFF14221C), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
          chipTheme: ChipThemeData(shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
        ),
        home: const Start(),
      );
}

String b64e(List<int> b) => base64Url.encode(b).replaceAll('=', '');
List<int> b64d(String s) => base64Url.decode(s + '=' * ((4 - s.length % 4) % 4));
String normCode(String c) => c.replaceAll(RegExp(r'[\s\-_]'), '').toUpperCase();
String hex(List<int> b) => b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
List<int> randomBytes(int n) => List<int>.generate(n, (_) => Random.secure().nextInt(256));

Future<List<int>> hmacSha256(List<int> key, String msg) async {
  final mac = await Hmac.sha256().calculateMac(utf8.encode(msg), secretKey: SecretKey(key));
  return mac.bytes;
}

String newPin() {
  final r = Random.secure();
  while (true) {
    final p = List.generate(6, (_) => r.nextInt(10)).join();
    if (p.split('').toSet().length < 3 || '0123456789'.contains(p) || '9876543210'.contains(p)) continue;
    return p;
  }
}

String newUser(String name) {
  const tr = {'ç': 'c', 'ğ': 'g', 'ı': 'i', 'ö': 'o', 'ş': 's', 'ü': 'u', 'â': 'a', 'î': 'i', 'û': 'u'};
  var s = name.replaceAll('İ', 'i').replaceAll('I', 'ı').toLowerCase();
  tr.forEach((k, v) => s = s.replaceAll(k, v));
  s = s.replaceAll(RegExp(r'[^a-z0-9]+'), '.').replaceAll(RegExp(r'^\.+|\.+$'), '');
  if (s.length > 20) s = s.substring(0, 20).replaceAll(RegExp(r'\.+$'), '');
  if (s.length < 2) s = 'ogretmen';
  return '$s.${List.generate(4, (_) => Random.secure().nextInt(10)).join()}';
}

String spaced(String pin) => pin.length == 6 ? '${pin.substring(0, 3)} ${pin.substring(3)}' : pin;

String newMaster() {
  const abc = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  final r = Random.secure();
  return List.generate(4, (_) => List.generate(4, (_) => abc[r.nextInt(abc.length)]).join()).join('-');
}

PreferredSizeWidget bar(String title, {List<Widget>? actions}) =>
    AppBar(
        title: Text(title),
        foregroundColor: Colors.white,
        actions: actions,
        flexibleSpace: Container(decoration: const BoxDecoration(gradient: heroGradient)),
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(bottom: Radius.circular(22))));

const heroGradient = LinearGradient(colors: [Color(0xFF0B5E42), Color(0xFF1A9B6E)], begin: Alignment.topLeft, end: Alignment.bottomRight);

void toast(BuildContext context, String msg) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(msg, style: const TextStyle(fontSize: 16)), behavior: SnackBarBehavior.floating));
}

Future<Map<String, String>> sealFor(String board, String boardPub, Map<String, dynamic> payload) async {
  final x = X25519();
  final eph = await x.newKeyPair();
  final shared = await x.sharedSecretKey(keyPair: eph, remotePublicKey: SimplePublicKey(b64d(boardPub), type: KeyPairType.x25519));
  final key = await Hkdf(hmac: Hmac.sha256(), outputLength: 32)
      .deriveKey(secretKey: shared, nonce: const <int>[], info: utf8.encode('okulix-kilit-v1|$board'));
  final iv = randomBytes(12);
  final box = await Chacha20.poly1305Aead().encrypt(utf8.encode(jsonEncode(payload)), secretKey: key, nonce: iv, aad: utf8.encode(board));
  final epub = (await eph.extractPublicKey()).bytes;
  return {'e': b64e(epub), 'i': b64e(iv), 'c': b64e(box.cipherText + box.mac.bytes)};
}

String errorText(String? e) => switch (e) {
      'okul_kodu' => 'Okul kodu yanlış. Yöneticiden doğru kodu alın.',
      'sifre' || 'pin' => 'PIN yanlış ya da bu tahtada böyle bir hesap yok.',
      'hesap_yok' => 'Bu tahtada hesabınız yok.',
      'pin_dolu' => 'Bu PIN bu tahtada başka bir öğretmende var. Profilim → "PIN\'imi değiştir" ile yeni PIN alın.',
      'eski_kod' => 'QR kod yenilendi. Lütfen tekrar okutun.',
      'kilitli_degil' => 'Tahta şu an açık. Bu işlem tahta kilitliyken yapılır.',
      'bekle' => 'Çok fazla deneme. Uygulamayı kapatıp 5 dakika sonra tekrar deneyin.',
      'okul_kodu_yok' => 'Bu tahtada okul kodu ayarlanmamış. Yöneticiye haber verin.',
      'kullanici_adi_dolu' => 'Hesap bu tahtaya eklenemedi. Uygulamayı güncelleyin ya da yöneticiye haber verin.',
      'ana_sifre' => 'Ana şifre yanlış.',
      'sifre_kisa' => 'PIN 6 haneli olmalı.',
      'baskasinin_oturumu' => 'Tahtada başka bir öğretmenin oturumu açık.',
      'oturum_yok' || 'kilitlenemez' => 'Tahta kilitli. Önce QR ile kilidi açın.',
      'imza' || 'kayitli_degil' => 'Bu telefon bu tahtada artık kayıtlı değil (tahta yeniden kurulmuş olabilir). '
          'Tahtayı listeden silin, sonra tahtadaki QR kodu okutarak yeniden ekleyin.',
      'saat' => 'Tahtanın saati yanlış. Tekrar deneyin; düzelmezse okul panelinden "Saati düzelt"e basın.',
      'ag' => 'Tahtaya ulaşılamadı. Telefon ile tahta aynı Wi-Fi ağında olmalı. Tahta açık mı?',
      'komut' => 'Bu özellik tahtadaki OKULIX sürümünde yok. Tahtayı güncelleyin.',
      'tekrar' => 'Komut iki kez gitti; bir kez daha deneyin.',
      'istek' => 'İstek bozuk gitti. Uygulamayı güncelleyin.',
      _ => 'Olmadı (${e ?? 'bilinmeyen hata'}).',
    };

class Account {
  String user, name, hitap, password, schoolCode, deviceKey, master;
  bool login;
  Account(this.user, this.name, this.hitap, this.password, this.schoolCode, this.deviceKey, this.master, {this.login = false});

  static Future<Account?> load() async {
    final s = await store.read(key: 'hesap');
    if (s == null) return null;
    final d = jsonDecode(s);
    final a = Account(d['u'], d['ad'], d['hitap'], d['sifre'], d['okul'] ?? '', d['cihaz'], d['ana'] ?? '', login: d['giris'] == true);
    if (a.master.isEmpty && !a.login) {
      a.master = newMaster();
      await a.save();
    }
    return a;
  }

  Future<void> save() => store.write(
      key: 'hesap',
      value: jsonEncode({'u': user, 'ad': name, 'hitap': hitap, 'sifre': password, 'okul': schoolCode, 'cihaz': deviceKey, 'ana': master, 'giris': login}));
}

class Board {
  String id, name, host;
  Board(this.id, this.name, this.host);
  Map<String, String> toJson() => {'b': id, 'a': name, 'h': host};
  static Board from(Map d) => Board('${d['b'] ?? ''}', '${d['a'] ?? ''}', '${d['h'] ?? ''}');
  String get title => name.isEmpty ? 'Tahta ${id.length > 6 ? id.substring(0, 6) : id}' : name;
}

Future<List<Board>> loadBoards() async {
  final s = await store.read(key: 'tahtalar2');
  if (s == null) return [];
  return (jsonDecode(s) as List).map((e) => Board.from(e as Map)).toList();
}

Future<void> saveBoards(List<Board> l) =>
    store.write(key: 'tahtalar2', value: jsonEncode(l.take(12).map((x) => x.toJson()).toList()));

Future<void> rememberBoard(Board b) async {
  if (b.id.isEmpty) return;
  final l = await loadBoards();
  l.removeWhere((x) => x.id == b.id);
  l.insert(0, b);
  await saveBoards(l);
}

Future<void> forgetBoard(String id) async => saveBoards((await loadBoards())..removeWhere((x) => x.id == id));

final Map<String, int> clockSkew = {};

int nowSec() => DateTime.now().millisecondsSinceEpoch ~/ 1000;

Future<Map<String, dynamic>> signedPost(Account a, Board b, String path, String what, Map<String, dynamic> extra,
    {bool retry = true}) async {
  final d = await _signedPost(a, b, path, what, extra);
  if (retry && d['hata'] == 'saat' && d['simdi'] is int) {
    clockSkew[b.id] = (d['simdi'] as int) - nowSec();
    return _signedPost(a, b, path, what, extra);
  }
  return d;
}

Future<Map<String, dynamic>> _signedPost(Account a, Board b, String path, String what, Map<String, dynamic> extra) async {
  final t = nowSec() + (clockSkew[b.id] ?? 0);
  final r = b64e(randomBytes(9));
  final msg = what == 'durum' ? 'durum|${b.id}|$t' : 'komut|${b.id}|$t|$r|${extra['k']}|${extra['a'] ?? ''}';
  final m = hex(await hmacSha256(b64d(a.deviceKey), msg));
  try {
    final res = await http
        .post(Uri.parse('http://${b.host}$path'), headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'u': a.user, 't': t, 'r': r, 'm': m, ...extra}))
        .timeout(const Duration(seconds: 5));
    final d = Map<String, dynamic>.from(jsonDecode(res.body.isEmpty ? '{}' : res.body));
    d['_kod'] = res.statusCode;
    return d;
  } catch (_) {
    return {'_kod': 0, 'hata': 'ag'};
  }
}

class Start extends StatefulWidget {
  const Start({super.key});
  @override
  State<Start> createState() => _StartState();
}

class _StartState extends State<Start> {
  Account? acc;
  bool loaded = false;
  @override
  void initState() {
    super.initState();
    Account.load().then((a) => setState(() {
          acc = a;
          loaded = true;
        }));
  }

  @override
  Widget build(BuildContext context) {
    if (!loaded) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    return acc == null ? Welcome(onDone: (a) => setState(() => acc = a)) : Home(acc: acc!, onReset: () => setState(() => acc = null));
  }
}

Widget field(String label, TextEditingController c, {bool secret = false, String? hint, int? max}) => Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: TextField(
          controller: c,
          obscureText: secret,
          autocorrect: false,
          maxLength: max,
          decoration: InputDecoration(labelText: label, hintText: hint, border: const OutlineInputBorder(), filled: true, fillColor: Colors.white)),
    );

Widget mainButton(String text, VoidCallback? onTap) => FilledButton(
    onPressed: onTap,
    style: FilledButton.styleFrom(backgroundColor: green, minimumSize: const Size.fromHeight(54)),
    child: Text(text, style: const TextStyle(fontSize: 18)));

class Welcome extends StatelessWidget {
  final void Function(Account) onDone;
  const Welcome({super.key, required this.onDone});
  @override
  Widget build(BuildContext context) => Scaffold(
        body: SafeArea(
          child: ListView(padding: const EdgeInsets.fromLTRB(24, 48, 24, 24), children: [
            const Icon(Icons.lock_open_rounded, size: 72, color: green),
            const SizedBox(height: 16),
            const Text('OKULIX Öğretmen', textAlign: TextAlign.center, style: TextStyle(fontSize: 28, fontWeight: FontWeight.w900)),
            const SizedBox(height: 8),
            const Text('Tahtanın kilidini QR kodla açın, tahtayı telefondan yönetin.',
                textAlign: TextAlign.center, style: TextStyle(fontSize: 16, color: Colors.black54)),
            const SizedBox(height: 36),
            card(
                icon: Icons.login_rounded,
                title: 'Hesabım var, giriş yap',
                sub: 'Hesabınız tahtada açıldıysa (kurulumda ya da Kilit Ayarları\'ndan)',
                main: true,
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => Login(onDone: onDone)))),
            card(
                icon: Icons.person_add_alt_1_rounded,
                title: 'Yeni hesap oluştur',
                sub: 'Okul kodunu yöneticiden alın',
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => Setup(onDone: onDone)))),
          ]),
        ),
      );
}

class Login extends StatefulWidget {
  final void Function(Account) onDone;
  const Login({super.key, required this.onDone});
  @override
  State<Login> createState() => _LoginState();
}

class _LoginState extends State<Login> {
  final pin = TextEditingController();
  String err = '';

  Future<void> done() async {
    final p = pin.text.replaceAll(' ', '');
    if (!RegExp(r'^\d{6}$').hasMatch(p)) return setState(() => err = 'Tahtada size verilen 6 haneli PIN\'i yazın.');
    final a = Account('', 'Öğretmen', 'Öğretmen', p, '', b64e(randomBytes(32)), '', login: true);
    await a.save();
    if (!mounted) return;
    Navigator.popUntil(context, (r) => r.isFirst);
    widget.onDone(a);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar('Giriş yap'),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          const Text('Tahtada size verilen 6 haneli PIN\'i yazın. Tahtadaki QR kodu ilk okuttuğunuzda tahta sizi '
              'PIN\'inizden tanır ve telefonunuz hesabınıza eklenir.', style: TextStyle(fontSize: 16)),
          const SizedBox(height: 18),
          Padding(
            padding: const EdgeInsets.only(bottom: 14),
            child: TextField(
                controller: pin,
                obscureText: true,
                autofocus: true,
                keyboardType: TextInputType.number,
                maxLength: 6,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 34, letterSpacing: 14, fontWeight: FontWeight.w800),
                decoration: const InputDecoration(labelText: 'PIN', border: OutlineInputBorder(), filled: true, fillColor: Colors.white),
                onSubmitted: (_) => done()),
          ),
          if (err.isNotEmpty) Padding(padding: const EdgeInsets.only(bottom: 12), child: Text(err, style: const TextStyle(color: Colors.red, fontSize: 16))),
          mainButton('Giriş yap', done),
        ]),
      );
}

class Setup extends StatefulWidget {
  final void Function(Account) onDone;
  const Setup({super.key, required this.onDone});
  @override
  State<Setup> createState() => _SetupState();
}

class _SetupState extends State<Setup> {
  final name = TextEditingController(), hitap = TextEditingController(), code = TextEditingController();
  String err = '';

  Future<void> done() async {
    if (name.text.trim().isEmpty) return setState(() => err = 'Adınızı yazın.');
    if (normCode(code.text).length < 6) return setState(() => err = 'Okul kodunu yöneticiden alın.');
    final a = Account(newUser(name.text.trim()), name.text.trim(), hitap.text.trim().isEmpty ? name.text.trim() : hitap.text.trim(),
        newPin(), code.text.trim(), b64e(randomBytes(32)), newMaster());
    if (!mounted) return;
    final ok = await Navigator.push<bool>(
        context, MaterialPageRoute(builder: (_) => MasterPage(master: a.master, pin: a.password, first: true)));
    if (ok != true) return;
    await a.save();
    if (!mounted) return;
    Navigator.popUntil(context, (r) => r.isFirst);
    widget.onDone(a);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar('Hesap oluştur'),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          const Text('Bir kez hesap oluşturun; sonra okuldaki her OKULIX tahtanın kilidini QR kodla açın ve tahtayı telefondan yönetin.',
              style: TextStyle(fontSize: 16)),
          const SizedBox(height: 18),
          field('Ad Soyad', name, hint: 'Mehmet Demir'),
          field('Size nasıl hitap edilsin?', hitap, hint: 'Mehmet Bey'),
          field('Okul kodu', code, hint: 'Yöneticiden alın'),
          const Text('Kullanıcı adı ve şifre yok: uygulama size 6 haneli bir PIN verir. Telefonunuz yanınızda değilse '
              'tahtada "Telefonum yok"a dokunup bu PIN\'i yazarsınız.', style: TextStyle(color: Colors.black54)),
          if (err.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 12), child: Text(err, style: const TextStyle(color: Colors.red, fontSize: 16))),
          const SizedBox(height: 18),
          mainButton('Kaydet', done),
        ]),
      );
}

class MasterPage extends StatefulWidget {
  final String master, pin;
  final bool first;
  const MasterPage({super.key, required this.master, this.pin = '', this.first = false});
  @override
  State<MasterPage> createState() => _MasterPageState();
}

class _MasterPageState extends State<MasterPage> {
  bool wrote = false;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar(widget.pin.isEmpty ? 'Ana şifreniz' : 'PIN\'iniz'),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          if (widget.pin.isNotEmpty) ...[
            const Text('PIN\'iniz: telefonunuz yanınızda değilken tahtada "Telefonum yok"a dokunup bunu yazarsınız. '
                'Okuldaki bütün OKULIX tahtalarda aynıdır.', style: TextStyle(fontSize: 16)),
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.symmetric(vertical: 22),
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(20)),
              child: Text(spaced(widget.pin),
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 46, fontWeight: FontWeight.w800, color: green, letterSpacing: 6, fontFamily: 'monospace')),
            ),
            const SizedBox(height: 16),
            const Text('📸 Bu ekranın ekran görüntüsünü alın. PIN\'inizi uygulamada "PIN\'im" bölümünde de her zaman görebilirsiniz.',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
            const SizedBox(height: 12),
          ],
          if (widget.pin.isEmpty) ...[
          const Text('Ana şifre: PIN\'inizi unutursanız bununla yenisini alırsınız (tahtada "PIN\'imi unuttum" ya da bu uygulamada '
              '"PIN\'imi değiştir"). Bir kâğıda yazıp saklayın.', style: TextStyle(fontSize: 16)),
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.symmetric(vertical: 28),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(20)),
            child: SelectableText(widget.master,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w800, color: green, letterSpacing: 2, fontFamily: 'monospace')),
          ),
          const SizedBox(height: 8),
          TextButton.icon(
              onPressed: () {
                Clipboard.setData(ClipboardData(text: widget.master));
                toast(context, 'Kopyalandı');
              },
              icon: const Icon(Icons.copy),
              label: const Text('Kopyala')),
          ],
          if (widget.first) ...[
            CheckboxListTile(
                value: wrote,
                onChanged: (v) => setState(() => wrote = v ?? false),
                title: Text(widget.pin.isEmpty ? 'Ana şifreyi bir yere yazdım' : 'Ekran görüntüsünü aldım'),
                controlAffinity: ListTileControlAffinity.leading),
            const SizedBox(height: 12),
            mainButton('Devam', wrote ? () => Navigator.pop(context, true) : null),
          ],
        ]),
      );
}

Widget card({required IconData icon, required String title, required String sub, bool main = false, VoidCallback? onTap, Widget? trailing}) => Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Material(
        color: main ? green : Colors.white,
        elevation: main ? 3 : 0.5,
        shadowColor: Colors.black26,
        borderRadius: BorderRadius.circular(24),
        child: InkWell(
          borderRadius: BorderRadius.circular(24),
          onTap: onTap,
          child: Padding(
            padding: EdgeInsets.all(main ? 24 : 18),
            child: Row(children: [
              Icon(icon, size: main ? 44 : 30, color: main ? Colors.white : green),
              const SizedBox(width: 16),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(title, style: TextStyle(fontSize: main ? 22 : 18, fontWeight: FontWeight.w800, color: main ? Colors.white : Colors.black87)),
                  const SizedBox(height: 2),
                  Text(sub, style: TextStyle(color: main ? Colors.white70 : Colors.black54)),
                ]),
              ),
              ?trailing,
            ]),
          ),
        ),
      ),
    );

class Home extends StatefulWidget {
  final Account acc;
  final VoidCallback onReset;
  const Home({super.key, required this.acc, required this.onReset});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  List<Board> boards = [];
  @override
  void initState() {
    super.initState();
    refresh();
  }

  void refresh() => loadBoards().then((l) {
        if (mounted) setState(() => boards = l);
      });

  String hello() {
    final h = DateTime.now().hour;
    return h < 12 ? 'Günaydın' : (h < 18 ? 'İyi günler' : 'İyi akşamlar');
  }

  Future<void> go(Widget page) async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => page));
    refresh();
  }

  Future<void> remote() async {
    if (boards.isEmpty) return toast(context, 'Önce bir tahtanın kilidini QR ile açın.');
    if (boards.length == 1) return go(Remote(acc: widget.acc, board: boards.first));
    go(Boards(acc: widget.acc));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar('OKULIX Öğretmen', actions: [
          IconButton(
              tooltip: 'Profilim',
              icon: const Icon(Icons.account_circle_outlined),
              onPressed: () => go(Profile(acc: widget.acc, onReset: widget.onReset))),
        ]),
        body: RefreshIndicator(
          onRefresh: () async => refresh(),
          child: ListView(padding: const EdgeInsets.all(20), children: [
            Container(
              padding: const EdgeInsets.fromLTRB(22, 22, 22, 22),
              margin: const EdgeInsets.only(bottom: 20),
              decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(26),
                  gradient: const LinearGradient(colors: [Color(0xFFE3F3EB), Color(0xFFFFF1E2)], begin: Alignment.topLeft, end: Alignment.bottomRight)),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${hello()}, ${widget.acc.hitap} 👋', style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800)),
                const SizedBox(height: 4),
                Text(boards.isEmpty ? 'Tahtadaki QR kodu okutarak başlayın.' : '${boards.length} tahta · son: ${boards.first.title}',
                    style: const TextStyle(color: Colors.black54, fontSize: 15)),
              ]),
            ),
            card(icon: Icons.qr_code_scanner, title: 'Kilidi aç', sub: 'Tahtadaki QR kodu okutun', main: true,
                onTap: () => go(Scan(acc: widget.acc, mode: ScanMode.unlock))),
            card(
                icon: Icons.settings_remote_outlined,
                title: 'Tahtayı yönet',
                sub: boards.isEmpty ? 'Slayt, sayaç, karartma, mesaj… telefondan' : 'Kumanda · ${boards.first.title}',
                onTap: remote),
            card(icon: Icons.upload_file_rounded, title: 'Tahtaya dosya gönder', sub: 'Tahtada "Telefondan Gönder"i açın, QR kodu okutun',
                onTap: () => go(Scan(acc: widget.acc, mode: ScanMode.send))),
            card(icon: Icons.password_rounded, title: 'PIN\'im', sub: 'Telefonunuz yokken tahtada yazdığınız 6 hane',
                onTap: () => showPin(context, widget.acc)),
            card(
                icon: Icons.school_outlined,
                title: 'Tahtalarım',
                sub: boards.isEmpty ? 'Açtığınız sınıflar burada görünür' : boards.map((b) => b.title).join(' · '),
                onTap: () => go(Boards(acc: widget.acc))),
            card(icon: Icons.help_outline, title: 'Yardım', sub: 'Sık sorulan sorular', onTap: () => go(const Help())),
          ]),
        ),
      );
}

class Boards extends StatefulWidget {
  final Account acc;
  const Boards({super.key, required this.acc});
  @override
  State<Boards> createState() => _BoardsState();
}

class _BoardsState extends State<Boards> {
  List<Board> boards = [];
  @override
  void initState() {
    super.initState();
    loadBoards().then((l) => setState(() => boards = l));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar('Tahtalarım'),
        body: boards.isEmpty
            ? const Center(
                child: Padding(
                    padding: EdgeInsets.all(32),
                    child: Text('Henüz tahta yok.\nBir tahtanın kilidini QR ile açınca burada görünür.',
                        textAlign: TextAlign.center, style: TextStyle(fontSize: 17, color: Colors.black54))))
            : ListView(padding: const EdgeInsets.all(20), children: [
                for (final b in boards)
                  card(
                      icon: Icons.co_present_outlined,
                      title: b.title,
                      sub: 'Kumandayı açmak için dokunun',
                      onTap: () => Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => Remote(acc: widget.acc, board: b))),
                      trailing: IconButton(
                          tooltip: 'Listeden çıkar',
                          icon: const Icon(Icons.close, color: Colors.black38),
                          onPressed: () async {
                            await forgetBoard(b.id);
                            setState(() => boards.removeWhere((x) => x.id == b.id));
                          })),
                const Text('Listeden çıkarmak yalnızca bu telefonu etkiler; tahtadaki hesabınız kalır.',
                    style: TextStyle(color: Colors.black45)),
              ]),
      );
}

class Remote extends StatefulWidget {
  final Account acc;
  final Board board;
  const Remote({super.key, required this.acc, required this.board});
  @override
  State<Remote> createState() => _RemoteState();
}

class _RemoteState extends State<Remote> {
  Map<String, dynamic>? info;
  bool loading = true, dark = false;

  @override
  void initState() {
    super.initState();
    status();
  }

  Future<void> status() async {
    setState(() => loading = true);
    final d = await signedPost(widget.acc, widget.board, '/kilit/durum', 'durum', {});
    if (!mounted) return;
    setState(() {
      loading = false;
      info = d;
    });
  }

  Future<bool> send(String k, [String a = '', String? okMsg]) async {
    HapticFeedback.lightImpact();
    final d = await signedPost(widget.acc, widget.board, '/kilit/komut', 'komut', {'k': k, 'a': a});
    if (!mounted) return false;
    if (d['_kod'] == 200) {
      if (okMsg != null) toast(context, okMsg);
      return true;
    }
    toast(context, errorText(d['hata']?.toString()));
    if (d['hata'] == 'oturum_yok' || d['hata'] == 'baskasinin_oturumu') status();
    return false;
  }

  String get statusLine {
    final d = info;
    if (d == null || loading) return 'Tahtaya bağlanılıyor…';
    if (d['_kod'] == 0) return 'Tahtaya ulaşılamadı · aynı Wi-Fi\'da mısınız?';
    if (d['_kod'] != 200) return errorText(d['hata']?.toString());
    final mode = d['mod'];
    if (mode == 'acik' && d['benim'] == true) return 'Oturumunuz açık · kumanda hazır ✓';
    if (mode == 'acik') return '${d['oturum']} kullanıyor';
    if (mode == 'kilitli') return 'Tahta kilitli · önce kilidi açın';
    return 'Giriş ekranında · önce kilidi açın';
  }

  bool get ready => info?['_kod'] == 200 && info?['mod'] == 'acik' && info?['benim'] == true;

  Widget pad(IconData icon, String label, VoidCallback onTap, {bool big = false, Color? color}) => Expanded(
        child: Padding(
          padding: const EdgeInsets.all(5),
          child: Material(
            color: color ?? Colors.white,
            elevation: 1,
            borderRadius: BorderRadius.circular(20),
            child: InkWell(
              borderRadius: BorderRadius.circular(20),
              onTap: onTap,
              child: SizedBox(
                height: big ? 120 : 92,
                child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                  Icon(icon, size: big ? 46 : 30, color: color != null ? Colors.white : green),
                  const SizedBox(height: 6),
                  Text(label,
                      textAlign: TextAlign.center,
                      style: TextStyle(fontWeight: FontWeight.w700, color: color != null ? Colors.white : Colors.black87)),
                ]),
              ),
            ),
          ),
        ),
      );

  Widget section(String t) => Padding(
      padding: const EdgeInsets.fromLTRB(6, 18, 6, 6),
      child: Text(t, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.black54, letterSpacing: .5)));

  Future<void> timer() async {
    final mins = await showModalBottomSheet<int>(
        context: context,
        showDragHandle: true,
        builder: (c) => SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
                child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Text('Sayaç', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
                  const Text('Tahtanın köşesinde büyük bir geri sayım çıkar; süre dolunca ses verir.', style: TextStyle(color: Colors.black54)),
                  const SizedBox(height: 14),
                  Wrap(spacing: 10, runSpacing: 10, children: [
                    for (final m in [1, 2, 3, 5, 10, 15, 20, 30, 40, 60, 80])
                      ActionChip(label: Text('$m dk', style: const TextStyle(fontSize: 17)), onPressed: () => Navigator.pop(c, m)),
                  ]),
                  const SizedBox(height: 14),
                  OutlinedButton.icon(onPressed: () => Navigator.pop(c, 0), icon: const Icon(Icons.stop), label: const Text('Sayacı durdur')),
                ]),
              ),
            ));
    if (mins == null) return;
    send('sayac', '${mins * 60}', mins == 0 ? 'Sayaç durduruldu' : '$mins dakikalık sayaç başladı');
  }

  Future<void> message() async {
    final c = TextEditingController();
    final text = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
              title: const Text('Tahtaya mesaj'),
              content: Column(mainAxisSize: MainAxisSize.min, children: [
                TextField(controller: c, autofocus: true, maxLength: 140, maxLines: 3, decoration: const InputDecoration(hintText: 'ör. Ödev: sayfa 42, 1-5 arası')),
                Wrap(spacing: 6, children: [
                  for (final s in ['Sessiz çalışma 🤫', 'Defterleri açın 📒', 'Teneffüs! 🔔', 'Ödev: '])
                    ActionChip(label: Text(s), onPressed: () => c.text = s),
                ]),
              ]),
              actions: [
                TextButton(onPressed: () => Navigator.pop(ctx, ''), child: const Text('Mesajı kaldır')),
                FilledButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), style: FilledButton.styleFrom(backgroundColor: green), child: const Text('Gönder')),
              ],
            ));
    if (text == null) return;
    send('mesaj', text, text.isEmpty ? 'Mesaj kaldırıldı' : 'Mesaj tahtada');
  }

  int classSize = 30;

  Future<int?> askNumber(String title, String hint, int start, {int min = 1, int max = 99}) async {
    final c = TextEditingController(text: '$start');
    final v = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
              title: Text(title),
              content: TextField(controller: c, autofocus: true, keyboardType: TextInputType.number, decoration: InputDecoration(helperText: hint)),
              actions: [
                TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Vazgeç')),
                FilledButton(onPressed: () => Navigator.pop(ctx, c.text), style: FilledButton.styleFrom(backgroundColor: green), child: const Text('Tamam')),
              ],
            ));
    final n = int.tryParse(v?.trim() ?? '');
    return n == null ? null : n.clamp(min, max);
  }

  Future<void> luckyNumber() async {
    final n = await askNumber('Rastgele numara', 'Sınıf mevcudu (1 ile kaç arası?)', classSize, min: 2);
    if (n == null) return;
    classSize = n;
    final pick = Random.secure().nextInt(n) + 1;
    HapticFeedback.mediumImpact();
    if (await send('mesaj', '🎲  $pick', null) && mounted) {
      showDialog(
          context: context,
          builder: (c) => AlertDialog(
                title: const Text('Rastgele numara'),
                content: Text('$pick', textAlign: TextAlign.center, style: const TextStyle(fontSize: 72, fontWeight: FontWeight.w900, color: green)),
                actions: [
                  TextButton(onPressed: () { Navigator.pop(c); send('mesaj', ''); }, child: const Text('Tahtadan kaldır')),
                  FilledButton(onPressed: () { Navigator.pop(c); luckyNumber(); }, style: FilledButton.styleFrom(backgroundColor: green), child: const Text('Yeniden çek')),
                ],
              ));
    }
  }

  Future<void> examTimer() async {
    final mins = await showModalBottomSheet<int>(
        context: context,
        showDragHandle: true,
        builder: (c) => SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
                child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Text('Sınav süresi', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
                  const Text('Tahtada büyük geri sayım ve "Sınav" mesajı çıkar; süre dolunca ses verir.', style: TextStyle(color: Colors.black54)),
                  const SizedBox(height: 14),
                  Wrap(spacing: 10, runSpacing: 10, children: [
                    for (final m in [20, 30, 40, 60, 80])
                      ActionChip(label: Text(m == 40 ? '40 dk (1 ders)' : (m == 80 ? '80 dk (2 ders)' : '$m dk'), style: const TextStyle(fontSize: 17)), onPressed: () => Navigator.pop(c, m)),
                    ActionChip(label: const Text('Başka…', style: TextStyle(fontSize: 17)), onPressed: () => Navigator.pop(c, -1)),
                  ]),
                ]),
              ),
            ));
    if (mins == null) return;
    final m = mins == -1 ? await askNumber('Sınav süresi', 'Dakika', 45, max: 240) : mins;
    if (m == null) return;
    if (await send('sayac', '${m * 60}', '$m dakikalık sınav başladı ✍️')) send('mesaj', 'Sınav · $m dakika ✍️');
  }

  Future<void> groups() async {
    final n = await askNumber('Grup yap', 'Sınıf mevcudu', classSize, min: 2);
    if (n == null) return;
    classSize = n;
    final g = await askNumber('Grup yap', 'Kaç grup?', 4, min: 2, max: 10);
    if (g == null) return;
    final nums = List.generate(n, (i) => i + 1)..shuffle(Random.secure());
    final out = List.generate(g, (_) => <int>[]);
    for (final (i, x) in nums.indexed) {
      out[i % g].add(x);
    }
    final text = [for (final (i, l) in out.indexed) '${i + 1}. grup: ${(l..sort()).join(', ')}'].join('\n');
    if (await send('mesaj', text.length > 300 ? text.substring(0, 300) : text, 'Gruplar tahtada 👥') && mounted) {
      showDialog(
          context: context,
          builder: (c) => AlertDialog(title: const Text('Gruplar'), content: Text(text, style: const TextStyle(fontSize: 17)), actions: [
                FilledButton(onPressed: () => Navigator.pop(c), style: FilledButton.styleFrom(backgroundColor: green), child: const Text('Tamam')),
              ]));
    }
  }

  Future<void> darkToggle() async {
    final on = !dark;
    if (await send('karart', on ? '1' : '0', on ? 'Ekran karartıldı' : 'Ekran açıldı')) setState(() => dark = on);
  }

  @override
  Widget build(BuildContext context) {
    final d = info ?? {};
    final where = [d['okul'], d['sinif']].where((x) => x != null && '$x'.isNotEmpty).join(' · ');
    return Scaffold(
      appBar: bar('Kumanda', actions: [IconButton(tooltip: 'Yenile', onPressed: status, icon: const Icon(Icons.refresh))]),
      body: RefreshIndicator(
        onRefresh: status,
        child: ListView(padding: const EdgeInsets.all(15), children: [
          Container(
            padding: const EdgeInsets.all(20),
            decoration: BoxDecoration(color: ready ? green : Colors.white, borderRadius: BorderRadius.circular(20)),
            child: Row(children: [
              Icon(ready ? Icons.cast_connected : Icons.cast, size: 40, color: ready ? Colors.white : green),
              const SizedBox(width: 14),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(where.isEmpty ? widget.board.title : where,
                      style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: ready ? Colors.white : Colors.black87)),
                  if ('${d['ders'] ?? ''}'.isNotEmpty) Text('${d['ders']}', style: TextStyle(color: ready ? Colors.white70 : Colors.black54)),
                  Text(statusLine, style: TextStyle(color: ready ? Colors.white : Colors.black54, fontWeight: FontWeight.w600)),
                ]),
              ),
              if (loading) const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5)),
            ]),
          ),
          if (!ready && !loading && d['_kod'] == 200)
            Padding(
                padding: const EdgeInsets.only(top: 10),
                child: mainButton('QR ile kilidi aç', () async {
                  await Navigator.push(context, MaterialPageRoute(builder: (_) => Scan(acc: widget.acc, mode: ScanMode.unlock)));
                  status();
                })),
          if ((d['program'] as List?)?.isNotEmpty ?? false) ...[
            section('BUGÜN'),
            SizedBox(
              height: 66,
              child: ListView(scrollDirection: Axis.horizontal, children: [
                for (final (i, l) in (d['program'] as List).indexed)
                  Container(
                    width: 92,
                    margin: const EdgeInsets.only(right: 8),
                    decoration: BoxDecoration(
                        color: d['simdi'] == i + 1 ? green : Colors.white, borderRadius: BorderRadius.circular(16)),
                    child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                      Text('${i + 1}. ders',
                          style: TextStyle(fontWeight: FontWeight.w800, color: d['simdi'] == i + 1 ? Colors.white : Colors.black87)),
                      Text('${l[0]}–${l[1]}', style: TextStyle(fontSize: 12, color: d['simdi'] == i + 1 ? Colors.white70 : Colors.black54)),
                    ]),
                  ),
              ]),
            ),
          ],
          section('SUNUM'),
          Row(children: [
            pad(Icons.chevron_left, 'Geri', () => send('tus', 'geri'), big: true),
            pad(Icons.chevron_right, 'İleri', () => send('tus', 'ileri'), big: true, color: green),
          ]),
          Row(children: [
            pad(Icons.slideshow, 'Sunumu başlat', () => send('tus', 'basla')),
            pad(Icons.close_fullscreen, 'Sunumu bitir', () => send('tus', 'bitir')),
          ]),
          section('SINIF'),
          Row(children: [
            pad(dark ? Icons.light_mode_outlined : Icons.dark_mode_outlined, dark ? 'Ekranı aç' : 'Ekranı karart', darkToggle,
                color: dark ? const Color(0xFF1D2622) : null),
            pad(Icons.timer_outlined, 'Sayaç', timer),
            pad(Icons.chat_bubble_outline, 'Mesaj', message),
          ]),
          Row(children: [
            pad(Icons.casino_outlined, 'Rastgele numara', luckyNumber),
            pad(Icons.assignment_outlined, 'Sınav süresi', examTimer),
            pad(Icons.groups_outlined, 'Grup yap', groups),
          ]),
          section('UYGULAMALAR'),
          Row(children: [
            pad(Icons.draw_outlined, 'Akıllı Tahta', () => send('ac', 'tahta', 'Akıllı Tahta açılıyor')),
            pad(Icons.gesture, 'Ekrana çiz', () => send('ac', 'ekrana-ciz', 'Ekrana çizim açılıyor')),
            pad(Icons.menu_book_outlined, 'Vikipedi', () => send('ac', 'vikipedi', 'Vikipedi açılıyor')),
          ]),
          section('SES'),
          Row(children: [
            pad(Icons.volume_down, 'Kıs', () => send('tus', 'ses-')),
            pad(Icons.volume_off_outlined, 'Sessiz', () => send('tus', 'sessiz')),
            pad(Icons.volume_up, 'Aç', () => send('tus', 'ses+')),
          ]),
          const SizedBox(height: 18),
          OutlinedButton.icon(
            onPressed: () async {
              if (await send('kilitle', '', 'Tahta kilitlendi 🔒')) status();
            },
            icon: const Icon(Icons.lock_outline),
            label: const Padding(padding: EdgeInsets.all(14), child: Text('Tahtayı kilitle', style: TextStyle(fontSize: 17))),
            style: OutlinedButton.styleFrom(foregroundColor: green, side: const BorderSide(color: green, width: 2), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18))),
          ),
          const SizedBox(height: 8),
          const Text('Kumanda yalnızca tahtada kendi oturumunuz açıkken çalışır.', textAlign: TextAlign.center, style: TextStyle(color: Colors.black45)),
        ]),
      ),
    );
  }
}

void showPin(BuildContext context, Account acc) {
  final isPin = RegExp(r'^\d{6}$').hasMatch(acc.password);
  showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
            title: const Text('PIN\'iniz', textAlign: TextAlign.center),
            content: Text(isPin ? spaced(acc.password) : 'Bu hesabın henüz PIN\'i yok. Profilim → "PIN\'imi değiştir" ile bir PIN alın.',
                textAlign: TextAlign.center,
                style: isPin ? const TextStyle(fontSize: 44, fontWeight: FontWeight.w800, color: green, letterSpacing: 4) : null),
            actions: [FilledButton(onPressed: () => Navigator.pop(c), child: const Text('Tamam'))],
          ));
}

class Profile extends StatelessWidget {
  final Account acc;
  final VoidCallback onReset;
  const Profile({super.key, required this.acc, required this.onReset});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar('Profilim'),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          Center(
            child: CircleAvatar(
                radius: 42,
                backgroundColor: green,
                child: Text(acc.name.isEmpty ? '?' : acc.name.characters.first.toUpperCase(),
                    style: const TextStyle(fontSize: 38, color: Colors.white, fontWeight: FontWeight.w800))),
          ),
          const SizedBox(height: 10),
          Text(acc.name, textAlign: TextAlign.center, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
          if (acc.schoolCode.isNotEmpty)
            Text('Okul kodu ${acc.schoolCode}', textAlign: TextAlign.center, style: const TextStyle(color: Colors.black54)),
          const SizedBox(height: 24),
          card(
              icon: Icons.pin_outlined,
              title: 'PIN\'im',
              sub: 'Telefonunuz yanınızda değilken tahtada yazdığınız 6 hane',
              onTap: () => showPin(context, acc)),
          card(
              icon: Icons.password,
              title: 'PIN\'imi değiştir',
              sub: 'Tahtadaki QR kodu okutarak',
              onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(
                      builder: (_) => acc.master.isNotEmpty
                          ? Scan(acc: acc, mode: ScanMode.password, master: acc.master, newPassword: newPin())
                          : ChangePassword(acc: acc)))),
          card(
              icon: Icons.delete_outline,
              title: 'Bu telefondaki hesabı sil',
              sub: 'Tahtalardaki hesabınız ve dosyalarınız kalır',
              onTap: () async {
                final ok = await showDialog<bool>(
                    context: context,
                    builder: (c) => AlertDialog(
                          title: const Text('Hesap bu telefondan silinsin mi?'),
                          content: const Text('Sonra “Hesabım var, giriş yap” ile PIN\'inizi yazarak tekrar girebilirsiniz.'),
                          actions: [
                            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Vazgeç')),
                            FilledButton(onPressed: () => Navigator.pop(c, true), style: FilledButton.styleFrom(backgroundColor: Colors.red), child: const Text('Sil')),
                          ],
                        ));
                if (ok == true) {
                  await store.delete(key: 'hesap');
                  await store.delete(key: 'tahtalar2');
                  if (context.mounted) Navigator.popUntil(context, (r) => r.isFirst);
                  onReset();
                }
              }),
        ]),
      );
}

class ChangePassword extends StatefulWidget {
  final Account acc;
  const ChangePassword({super.key, required this.acc});
  @override
  State<ChangePassword> createState() => _ChangePasswordState();
}

class _ChangePasswordState extends State<ChangePassword> {
  final master = TextEditingController();
  String err = '';

  @override
  void initState() {
    super.initState();
    master.text = widget.acc.master;
  }

  void next() {
    if (master.text.replaceAll(RegExp(r'[\s_-]'), '').length < 8) return setState(() => err = 'Ana şifrenizi yazın.');
    Navigator.pushReplacement(context,
        MaterialPageRoute(builder: (_) => Scan(acc: widget.acc, mode: ScanMode.password, master: master.text.trim(), newPassword: newPin())));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar('PIN\'imi değiştir'),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          const Text('Uygulama size yeni bir PIN verir. Yeni PIN, QR kodunu okuttuğunuz tahtada geçerli olur; diğer tahtalarda '
              'de değiştirmek için oralarda da okutun. Tahta kilitliyken ya da giriş ekranındayken yapın.',
              style: TextStyle(fontSize: 16)),
          const SizedBox(height: 18),
          field('Ana şifre', master),
          if (err.isNotEmpty) Padding(padding: const EdgeInsets.only(bottom: 12), child: Text(err, style: const TextStyle(color: Colors.red, fontSize: 16))),
          mainButton('QR kodu okut', next),
        ]),
      );
}

class Help extends StatelessWidget {
  const Help({super.key});
  static const qa = [
    ('Tahtanın kilidini nasıl açarım?', 'Ana sayfada "Kilidi aç"a dokunun ve tahtadaki QR kodu okutun. İlk seferde hesabınız o tahtaya eklenir.'),
    ('Telefonum yanımda değil.', 'Tahtada "Telefonum yok"a dokunun ve 6 haneli PIN\'inizi yazın.'),
    ('Wi-Fi yok, kilit açılmıyor.', '"Kilidi aç" ile QR kodu yine okutun: tahtaya ulaşılamazsa uygulama 6 haneli bir kod gösterir; onu tahtada "Telefonum yok" ekranına yazın.'),
    ('Kumanda ne işe yarar?', 'Tahtada oturumunuz açıkken slaytları ilerletir, sayaç başlatır, ekranı karartır, tahtaya mesaj yazar, uygulama açar ve sesi ayarlar.'),
    ('Başka öğretmen tahtayı açmak isterse?', 'Tahtada bir soru çıkar. "Evet" denirse önceki ders kaydedilir ve oturum kapanır; sonra yeni öğretmenin oturumu açılır.'),
    ('PIN\'imi unuttum.', 'Ana sayfada "PIN\'im"e dokunun. Değiştirmek için Profilim → "PIN\'imi değiştir".'),
    ('Telefonumu da kaybettim.', 'Okul yöneticisine başvurun; Kilit Ayarları\'ndan size yeni PIN verebilir.'),
    ('Tahtaya nasıl dosya gönderirim?', 'Tahtada "Telefondan Gönder"i açın. Uygulamada "Tahtaya dosya gönder"e dokunup QR kodu okutun, açılan sayfada "Dosya seç".'),
  ];
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar('Yardım'),
        body: ListView(padding: const EdgeInsets.all(15), children: [
          for (final (q, a) in qa)
            Card(
              elevation: 0,
              color: Colors.white,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
              child: ExpansionTile(
                  shape: const Border(),
                  title: Text(q, style: const TextStyle(fontWeight: FontWeight.w700)),
                  childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                  children: [Text(a, style: const TextStyle(fontSize: 16))]),
            ),
        ]),
      );
}

enum ScanMode { unlock, code, password, send }

class Scan extends StatefulWidget {
  final Account acc;
  final ScanMode mode;
  final String master, newPassword;
  const Scan({super.key, required this.acc, required this.mode, this.master = '', this.newPassword = ''});
  @override
  State<Scan> createState() => _ScanState();
}

class _ScanState extends State<Scan> {
  bool busy = false, ok = false, relogin = false, needCode = false;
  late String status = widget.mode == ScanMode.send
      ? 'Tahtada "Telefondan Gönder"i açın ve oradaki QR kodu kameraya gösterin.'
      : 'Tahtadaki QR kodu kameraya gösterin.';
  String? code;
  Board? board;

  Future<void> onQr(String raw) async {
    if (busy) return;
    final uri = Uri.tryParse(raw);
    if (uri == null) return;
    if (widget.mode == ScanMode.send) return openSend(uri);
    final web = (uri.scheme == 'http' || uri.scheme == 'https') && uri.path.startsWith('/w') && uri.fragment.isNotEmpty;
    if (!web && (uri.scheme != 'okulix' || uri.host != 'kilit')) return;
    final q = web ? Uri.splitQueryString(uri.fragment) : uri.queryParameters;
    if (q['b'] == null || q['n'] == null || q['h'] == null) return;
    setState(() {
      busy = true;
      status = 'Tahtaya bağlanılıyor…';
    });
    final a = widget.acc;
    final dev = b64d(a.deviceKey);
    final b = Board(q['b']!, q['a'] ?? '', q['h']!);
    final nonce = q['n']!;
    final codeMac = await hmacSha256(dev, 'kod|${b.id}|$nonce');
    final c = ((codeMac[0] << 24 | codeMac[1] << 16 | codeMac[2] << 8 | codeMac[3]) % 1000000).toString().padLeft(6, '0');
    if (widget.mode == ScanMode.code) {
      return setState(() {
        code = c;
        status = 'Tahtada "Telefonum yok"a dokunun ve bu kodu yazın.';
      });
    }
    try {
      if (widget.mode == ScanMode.password) return await changePassword(b, nonce, q['k'] ?? '');
      final m = hex(await hmacSha256(dev, 'ac|${b.id}|$nonce'));
      var r = await http
          .post(Uri.parse('http://${b.host}/kilit/ac'), headers: {'Content-Type': 'application/json'},
              body: jsonEncode({'u': a.user, 'n': nonce, 'm': m}))
          .timeout(const Duration(seconds: 6));
      if (r.statusCode == 404) r = await register(b, nonce, q['k'] ?? ''); // first time on this board
      final d = jsonDecode(r.body);
      if (r.statusCode == 200) {
        await rememberBoard(b);
        if (a.login && (d['u'] ?? '').toString().isNotEmpty && a.user != d['u'].toString()) {
          a.user = d['u'].toString();
          await a.save();
        }
        if (a.login && (a.name == a.user || a.name == 'Öğretmen') && (d['ad'] ?? '').toString().isNotEmpty) {
          a.name = a.hitap = d['ad'].toString();   // the board knows the teacher's name
          await a.save();
        }
        HapticFeedback.mediumImpact();
        setState(() {
          ok = true;
          board = b;
          status = d['gecis'] == true
              ? 'Tahtada onaylayın ✋\nTahtadaki oturum kapatılıp sizin için açılacak.'
              : 'Kilit açıldı ✓\nHoş geldiniz, ${d['ad'] ?? a.hitap}';
        });
      } else {
        final e = d['hata']?.toString();
        setState(() {
          status = errorText(e);
          relogin = a.login && (e == 'sifre' || e == 'pin' || e == 'hesap_yok');
          needCode = a.login && e == 'hesap_yok' && a.schoolCode.isEmpty;
          if (needCode) status = 'Bu tahtada hesabınız yok. Okul kodunu bir kez yazın; telefonunuz bu okuldaki bütün tahtalarda kendini kaydeder.';
        });
      }
    } catch (_) {
      setState(() {
        code = c;
        status = 'Tahtaya ulaşılamadı (aynı Wi-Fi\'da mısınız?).\nTahtada "Telefonum yok"a dokunup bu kodu yazın:';
      });
    }
  }

  Future<void> openSend(Uri uri) async {
    final ok = (uri.scheme == 'http' || uri.scheme == 'https') && uri.pathSegments.length == 1 && !uri.path.startsWith('/w');
    if (!ok) {
      if (status != _sendHint) setState(() => status = _sendHint);
      return;
    }
    setState(() {
      busy = true;
      status = 'Gönderme sayfası açılıyor…';
    });
    final opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!mounted) return;
    if (opened) return Navigator.pop(context);
    setState(() => status = 'Sayfa açılamadı. Telefonun tarayıcısına şunu yazın:\n$uri');
  }

  static const _sendHint = 'Bu, kilit ekranının QR kodu. Tahtada "Telefondan Gönder"i açıp oradaki kodu okutun.';

  Future<void> askCode() async {
    final a = widget.acc;
    final c = TextEditingController();
    final ok = await showDialog<bool>(
        context: context,
        builder: (d) => AlertDialog(
              title: const Text('Okul kodu'),
              content: Column(mainAxisSize: MainAxisSize.min, children: [
                const Text('Okul kodunu yöneticiden ya da tahtadaki Kilit Ayarları\'ndan alın.'),
                const SizedBox(height: 12),
                field('Okul kodu', c, hint: 'ABCD-EFGH'),
              ]),
              actions: [
                TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Vazgeç')),
                FilledButton(onPressed: () => Navigator.pop(d, true), child: const Text('Kaydet')),
              ],
            ));
    if (ok != true || normCode(c.text).length < 6) return;
    a.schoolCode = c.text.trim();
    a.login = false;
    await a.save();
    setState(() {
      needCode = false;
      relogin = false;
      busy = false;
      status = 'Kaydedildi. Tahtadaki QR kodu tekrar okutun.';
    });
  }

  Future<void> fixLogin() async {
    final a = widget.acc;
    final p = TextEditingController();
    final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
              title: const Text('PIN\'inizi yazın'),
              content: TextField(
                  controller: p,
                  obscureText: true,
                  autofocus: true,
                  keyboardType: TextInputType.number,
                  maxLength: 6,
                  decoration: const InputDecoration(labelText: 'Tahtada verilen 6 haneli PIN', border: OutlineInputBorder())),
              actions: [
                TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Vazgeç')),
                FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Kaydet')),
              ],
            ));
    if (ok != true || !RegExp(r'^\d{6}$').hasMatch(p.text.trim())) return;
    a.user = '';
    a.password = p.text.trim();
    await a.save();
    setState(() {
      relogin = false;
      busy = false;
      status = 'Kaydedildi. Tahtadaki QR kodu tekrar okutun.';
    });
  }

  Future<http.Response> register(Board b, String nonce, String pub) async {
    final a = widget.acc;
    final Map<String, dynamic> payload;
    if (a.login) {
      payload = {'pin': a.password, 'cihaz': a.deviceKey, 'n': nonce, 'giris': true};
    } else {
      final kanit = hex(await hmacSha256(utf8.encode(normCode(a.schoolCode)), 'kayit|${a.user}|$nonce'));
      payload = {'u': a.user, 'ad': a.name, 'hitap': a.hitap, 'sifre': a.password, 'cihaz': a.deviceKey, 'n': nonce, 'kanit': kanit, 'ana': a.master};
    }
    final body = await sealFor(b.id, pub, payload);
    return http
        .post(Uri.parse('http://${b.host}/kilit/kayit'), headers: {'Content-Type': 'application/json'}, body: jsonEncode(body))
        .timeout(const Duration(seconds: 8));
  }

  Future<void> changePassword(Board b, String nonce, String pub) async {
    final a = widget.acc;
    final body = await sealFor(b.id, pub, {'u': a.user, 'n': nonce, 'ana': widget.master, 'yeni': widget.newPassword});
    final r = await http
        .post(Uri.parse('http://${b.host}/kilit/sifre'), headers: {'Content-Type': 'application/json'}, body: jsonEncode(body))
        .timeout(const Duration(seconds: 8));
    final d = jsonDecode(r.body);
    if (r.statusCode == 200) {
      a.password = widget.newPassword;
      await a.save();
      setState(() {
        ok = true;
        status = 'Yeni PIN\'iniz: ${spaced(widget.newPassword)} ✓\nBu tahtada geçerli. Not alın; Profilim → PIN\'im\'de de görünür.';
      });
    } else {
      setState(() => status = errorText(d['hata']?.toString()));
    }
  }

  String get title => switch (widget.mode) {
        ScanMode.code => 'Kod göster',
        ScanMode.password => 'PIN\'imi değiştir',
        ScanMode.send => 'Tahtaya dosya gönder',
        _ => 'Kilidi aç'
      };

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: bar(title),
        body: Column(children: [
          if (!busy)
            Expanded(
                child: MobileScanner(onDetect: (cap) {
              for (final b in cap.barcodes) {
                if (b.rawValue != null) onQr(b.rawValue!);
              }
            })),
          if (busy)
            Expanded(
              child: Center(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    Icon(ok ? Icons.lock_open : (code != null ? Icons.pin : Icons.hourglass_top), size: 80, color: green),
                    const SizedBox(height: 16),
                    Text(status, textAlign: TextAlign.center, style: const TextStyle(fontSize: 20)),
                    if (code != null)
                      Padding(
                          padding: const EdgeInsets.only(top: 20),
                          child: Text(code!, style: const TextStyle(fontSize: 54, fontWeight: FontWeight.w800, letterSpacing: 8))),
                    const SizedBox(height: 28),
                    if (needCode)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 12),
                        child: FilledButton.icon(
                            onPressed: askCode,
                            icon: const Icon(Icons.school_outlined),
                            label: const Text('Okul kodunu gir')),
                      ),
                    if (relogin)
                      FilledButton.icon(
                          onPressed: fixLogin,
                          icon: const Icon(Icons.edit_outlined),
                          label: const Text('PIN\'i yeniden yaz')),
                    if (ok && board != null && widget.mode == ScanMode.unlock) ...[
                      FilledButton.icon(
                          onPressed: () => Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => Remote(acc: widget.acc, board: board!))),
                          icon: const Icon(Icons.settings_remote_outlined),
                          label: const Text('Kumandayı aç'),
                          style: FilledButton.styleFrom(backgroundColor: green, minimumSize: const Size(220, 50))),
                      const SizedBox(height: 8),
                    ],
                    OutlinedButton(onPressed: () => Navigator.pop(context), style: OutlinedButton.styleFrom(minimumSize: const Size(220, 50)), child: const Text('Tamam')),
                  ]),
                ),
              ),
            ),
          if (!busy) Padding(padding: const EdgeInsets.all(16), child: Text(status, style: const TextStyle(fontSize: 17))),
        ]),
      );
}
