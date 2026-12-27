// Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI
import PDFKit
import UniformTypeIdentifiers

// @State est une macro absente des outils en ligne de commande : on vise le type directement.
typealias Local = SwiftUI.State

// MARK: - Données

extension Date {
    /// Date dans la langue de l'app.
    func fr(_ d: Date.FormatStyle.DateStyle) -> String {
        formatted(Date.FormatStyle(date: d, time: .shortened, locale: Locale(identifier: Bundle.main.preferredLocalizations.first ?? "fr")))
    }
}

/// Ce que l'app fabrique. « simple » : Word au fil du texte, sans la mise en page.
enum Format: String, Codable, CaseIterable, Identifiable {
    case word, simple, pdf, md, txt
    var id: Self { self }
    var titre: LocalizedStringKey {
        switch self {
        case .word: "Word, comme l'original"
        case .simple: "Word, texte simple"
        case .pdf: "PDF cherchable"
        case .md: "Markdown"
        case .txt: "Texte brut"
        }
    }
    var aide: LocalizedStringKey {
        switch self {
        case .word: "Images, tableaux et mise en page restent en place."
        case .simple: "Un document continu, plus facile à réécrire en entier."
        case .pdf: "Même aspect que l'original, mais on peut chercher et copier le texte."
        case .md: "Titres et tableaux gardés, pour les notes et les sites."
        case .txt: "Seulement les mots, sans mise en forme."
        }
    }
    var arguments: [String] { self == .word ? [] : self == .simple ? ["--simple"] : ["--format", rawValue] }
    var estWord: Bool { self == .word || self == .simple }
}

enum Etat: String, Codable { case attente, encours, fini, echec, annule }

struct Doc: Identifiable, Codable, Equatable {
    var id = UUID()
    var source: String
    var sortie: String?
    var date = Date()
    var pages = 0
    var page = 0
    var etat = Etat.attente
    var message: String?
    var plage = ""
    var duree: Double?
    var simple: Bool?          // historique de la version 2.0
    var format: Format?
    var exactes: Int?

    var genre: Format { format ?? (simple == true ? .simple : .word) }
    var nom: String { (source as NSString).lastPathComponent }
    var actif: Bool { etat == .attente || etat == .encours }
    var resultatPresent: Bool { sortie.map { FileManager.default.fileExists(atPath: $0) } ?? false }
}

@MainActor
final class Atelier: ObservableObject {
    static let types: [UTType] = [.pdf, .image]
    @Published var docs: [Doc] = []
    @Published var selection: UUID?
    @Published var alerte: String?
    @Published var outils = false
    @Published var fichiersOutils: [URL] = []
    private var process: Process?
    private let dossier: URL
    private var fichier: URL { dossier.appendingPathComponent("historique.json") }
    private let reglages = UserDefaults.standard

    init() {
        let base = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/decalque")
        // DECALQUE_DONNEES : dossier d'historique séparé pour les essais
        dossier = ProcessInfo.processInfo.environment["DECALQUE_DONNEES"].map { URL(fileURLWithPath: $0) } ?? base
        if let d = try? Data(contentsOf: fichier) {
            if let l = try? JSONDecoder().decode([Doc].self, from: d) { docs = l }
            else { try? FileManager.default.copyItem(at: fichier, to: fichier.appendingPathExtension("illisible")) }
        }
        for i in docs.indices where docs[i].actif { docs[i].etat = .annule; docs[i].message = String(localized: "Interrompu à la fermeture de l'app") }
    }

    func enregistrer() {
        do { try JSONEncoder().encode(docs).write(to: fichier, options: .atomic) }
        catch { alerte = String(localized: "Historique non enregistré : \(error.localizedDescription)") }
    }

    func ajouter(_ urls: [URL], plage: String = "", format: Format? = nil) {
        let bons = urls.filter { u in
            guard let t = UTType(filenameExtension: u.pathExtension) else { return false }
            return Self.types.contains { t.conforms(to: $0) }
        }
        if bons.count < urls.count { alerte = String(localized: "Seuls les PDF et les images sont pris en charge.") }
        guard !bons.isEmpty else { return }
        let nouveaux = bons.map { Doc(source: $0.path, plage: $0.pathExtension.lowercased() == "pdf" ? plage : "", format: format ?? Format(rawValue: reglages.string(forKey: "format") ?? "") ?? .word) }
        docs.insert(contentsOf: nouveaux.reversed(), at: 0)
        selection = nouveaux.first?.id
        enregistrer(); suivant()
    }

    func choisir(plage: String) {
        let p = NSOpenPanel()
        p.allowedContentTypes = Self.types
        p.allowsMultipleSelection = true
        p.prompt = String(localized: "Convertir")
        p.message = String(localized: "Choisis les scans, photos ou PDF à convertir")
        if p.runModal() == .OK { ajouter(p.urls, plage: plage) }
    }

    private func modifier(_ id: UUID, _ f: (inout Doc) -> Void) {
        if let i = docs.firstIndex(where: { $0.id == id }) { f(&docs[i]) }
    }

    private func suivant() {
        guard process == nil, let d = docs.last(where: { $0.etat == .attente }) else { return }
        let p = Process(), tuyau = Pipe(), debut = Date(), id = d.id
        p.executableURL = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".local/bin/decalque")
        var args = ["--json", "--langue", Locale.preferredLanguages.first ?? "fr-FR"] + d.genre.arguments
        if !d.plage.isEmpty { args += ["--pages", d.plage] }
        if let r = reglages.string(forKey: "dossierSortie"), !r.isEmpty { args += ["--dossier", r] }
        p.arguments = args + ["--", d.source]
        p.standardOutput = tuyau
        p.standardError = FileHandle.nullDevice
        do { try p.run() } catch {
            modifier(id) { $0.etat = .echec; $0.message = String(localized: "Moteur introuvable. Lance l'installation décrite dans le README.") }
            enregistrer(); suivant(); return
        }
        process = p
        modifier(id) { $0.etat = .encours; $0.page = 0; $0.message = nil }
        DispatchQueue.global(qos: .userInitiated).async {
            var reste = Data()
            while true {
                let bout = tuyau.fileHandleForReading.availableData
                if bout.isEmpty { break }
                reste.append(bout)
                while let n = reste.firstIndex(of: 10) {
                    let ligne = Data(reste[reste.startIndex..<n]); reste = Data(reste[(n + 1)...])
                    DispatchQueue.main.async { self.evenement(id, ligne) }
                }
            }
            p.waitUntilExit()
            DispatchQueue.main.async { self.termine(id, debut) }
        }
    }

    private func evenement(_ id: UUID, _ ligne: Data) {
        guard let e = try? JSONSerialization.jsonObject(with: ligne) as? [String: Any], let t = e["evt"] as? String else { return }
        modifier(id) { d in
            guard d.etat == .encours else { return }
            switch t {
            case "page": d.page = e["n"] as? Int ?? 0; d.pages = e["total"] as? Int ?? 0
            case "fini": d.sortie = e["sortie"] as? String; d.pages = e["pages"] as? Int ?? d.pages; d.exactes = e["exactes"] as? Int
            case "attention": d.message = e["message"] as? String
            case "echec": d.etat = .echec; d.message = e["message"] as? String
            default: break
            }
        }
    }

    private func termine(_ id: UUID, _ debut: Date) {
        process = nil
        modifier(id) { d in
            guard d.etat == .encours else { return }
            if d.sortie != nil { d.etat = .fini; d.duree = Date().timeIntervalSince(debut) }
            else { d.etat = .echec; d.message = String(localized: "Le moteur s'est arrêté de façon inattendue.") }
        }
        enregistrer()
        if let d = docs.first(where: { $0.id == id }), d.etat == .fini, let s = d.sortie {
            if reglages.bool(forKey: "ouvrirFin") { NSWorkspace.shared.open(URL(fileURLWithPath: s)) }
            else if !NSApp.isActive { NSApp.requestUserAttention(.informationalRequest) }
        }
        suivant()
    }

    func annuler(_ d: Doc) {
        let enCours = d.etat == .encours
        modifier(d.id) { $0.etat = .annule; $0.message = String(localized: "Annulé") }
        if enCours { process?.terminate() }
        enregistrer()
    }

    func refaire(_ d: Doc) {
        guard FileManager.default.fileExists(atPath: d.source) else { alerte = String(localized: "L'original a été déplacé ou supprimé."); return }
        ajouter([URL(fileURLWithPath: d.source)], plage: d.plage, format: d.genre)
    }

    /// Rendu PDF du Word, refait s'il a été modifié depuis.
    func apercu(_ d: Doc) async -> String? {
        guard let s = d.sortie, let mot = Self.modifie(s) else { return nil }
        if d.genre == .pdf { return s }
        guard d.genre.estWord else { return nil }
        let dir = dossier.appendingPathComponent("apercus"), pdf = dir.appendingPathComponent("\(d.id).pdf")
        if let v = Self.modifie(pdf.path), v >= mot { return pdf.path }
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let p = Process()
        p.executableURL = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".local/bin/decalque")
        p.arguments = ["--apercu", pdf.path, "--", s]
        p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
        let ok: Bool = await withCheckedContinuation { c in
            p.terminationHandler = { c.resume(returning: $0.terminationStatus == 0) }
            do { try p.run() } catch { p.terminationHandler = nil; c.resume(returning: false) }
        }
        return ok ? pdf.path : nil
    }
    static func modifie(_ c: String) -> Date? { (try? FileManager.default.attributesOfItem(atPath: c))?[.modificationDate] as? Date }
    private func oublier(_ d: Doc) { try? FileManager.default.removeItem(at: dossier.appendingPathComponent("apercus/\(d.id).pdf")) }

    func retirer(_ d: Doc) {
        if d.actif { annuler(d) }
        oublier(d)
        docs.removeAll { $0.id == d.id }
        if selection == d.id { selection = nil }
        enregistrer()
    }

    func vider() { docs.filter { !$0.actif }.forEach(oublier); docs.removeAll { !$0.actif }; selection = nil; enregistrer() }
    func quitter() { process?.terminate() }
}

// MARK: - App

final class Delegue: NSObject, NSApplicationDelegate {
    @MainActor static let atelier = Atelier()
    func application(_ application: NSApplication, open urls: [URL]) { Self.atelier.ajouter(urls) }
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { true }
    #if ESSAI
    func applicationDidFinishLaunching(_ n: Notification) { Essai.lancer(Self.atelier) }
    #endif
    func applicationWillTerminate(_ n: Notification) { Self.atelier.quitter() }
}

@main
struct DecalqueApp: App {
    @NSApplicationDelegateAdaptor(Delegue.self) var delegue
    @AppStorage("plage") private var plage = ""
    var body: some Scene {
        Window("Décalque", id: "principale") {
            Principale().environmentObject(Delegue.atelier).frame(minWidth: 820, minHeight: 520)
        }
        .defaultSize(width: 1080, height: 700)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button("Ouvrir…") { Delegue.atelier.choisir(plage: "") }.keyboardShortcut("o")
                Button("Nouveau document") { Delegue.atelier.selection = nil }.keyboardShortcut("n")
                Button("Outils PDF") { Delegue.atelier.selection = nil; Delegue.atelier.outils = true }.keyboardShortcut("t")
            }
        }
        Settings { Reglages() }
    }
}

// MARK: - Vues

struct Principale: View {
    @EnvironmentObject var a: Atelier
    @Local private var recherche = ""
    @Local private var survol = false
    @Local private var confirmer = false

    private var visibles: [Doc] {
        recherche.isEmpty ? a.docs : a.docs.filter { $0.nom.localizedCaseInsensitiveContains(recherche) }
    }
    private var groupes: [(String, [Doc])] {
        let c = Calendar.current
        let g: [(String, (Doc) -> Bool)] = [
            (String(localized: "En cours"), { $0.actif }),
            (String(localized: "Aujourd'hui"), { !$0.actif && c.isDateInToday($0.date) }),
            (String(localized: "Hier"), { !$0.actif && c.isDateInYesterday($0.date) }),
            (String(localized: "Plus ancien"), { !$0.actif && !c.isDateInToday($0.date) && !c.isDateInYesterday($0.date) })]
        return g.map { t, f in (t, visibles.filter(f)) }.filter { !$0.1.isEmpty }
    }

    var body: some View {
        NavigationSplitView {
            List(selection: $a.selection) {
                ForEach(groupes, id: \.0) { titre, docs in
                    Section(titre) {
                        ForEach(docs) { d in
                            Ligne(d: d).tag(d.id as UUID?).contextMenu { Actions(d: d) }
                        }
                    }
                }
            }
            .overlay {
                if visibles.isEmpty {
                    Text(recherche.isEmpty ? String(localized: "Tes documents convertis\napparaîtront ici") : String(localized: "Aucun résultat"))
                        .multilineTextAlignment(.center).foregroundStyle(.secondary)
                }
            }
            .searchable(text: $recherche, placement: .sidebar, prompt: "Rechercher")
            .navigationSplitViewColumnWidth(min: 230, ideal: 270, max: 360)
        } detail: {
            Group {
                if let d = a.docs.first(where: { $0.id == a.selection }) { Detail(d: d).id(d.id) } else {
                    VStack(spacing: 0) {
                        Picker("Mode", selection: $a.outils) { Text("Lire et convertir").tag(false); Text("Outils PDF").tag(true) }
                            .pickerStyle(.segmented).labelsHidden().frame(width: 300).padding(.top, 14)
                        if a.outils { VueOutils(fichiers: $a.fichiersOutils) } else { Accueil() }
                    }
                }
            }
            .toolbar {
                ToolbarItemGroup {
                    Button { a.selection = nil } label: { Label("Nouveau", systemImage: "plus") }.help("Convertir un nouveau document")
                    Button { confirmer = true } label: { Label("Vider l'historique", systemImage: "clock.badge.xmark") }
                        .help("Vider l'historique").disabled(!a.docs.contains { !$0.actif })
                    SettingsLink { Label("Réglages", systemImage: "gearshape") }.help("Réglages")
                }
            }
        }
        .overlay {
            if survol {
                RoundedRectangle(cornerRadius: 14).strokeBorder(Color.accentColor, lineWidth: 4)
                    .background(Color.accentColor.opacity(0.10)).allowsHitTesting(false)
            }
        }
        .dropDestination(for: URL.self) { urls, _ in
            if a.outils && a.selection == nil {
                a.fichiersOutils += urls.filter { u in !a.fichiersOutils.contains(u) && UTType(filenameExtension: u.pathExtension).map { t in Atelier.types.contains { t.conforms(to: $0) } } ?? false }
            } else { a.ajouter(urls) }
            return true
        } isTargeted: { survol = $0 }
        .confirmationDialog("Vider l'historique ?", isPresented: $confirmer) {
            Button("Vider l'historique", role: .destructive) { a.vider() }
            Button("Annuler", role: .cancel) {}
        } message: { Text("Tes documents convertis et tes originaux ne sont pas supprimés.") }
        .alert("Décalque", isPresented: .init(get: { a.alerte != nil }, set: { if !$0 { a.alerte = nil } })) {
            Button("OK") {}
        } message: { Text(a.alerte ?? "") }
    }
}

struct Ligne: View {
    let d: Doc
    var body: some View {
        HStack(spacing: 10) {
            icone.frame(width: 20)
            VStack(alignment: .leading, spacing: 2) {
                Text(d.nom).lineLimit(1).truncationMode(.middle)
                Text(detail).font(.caption).foregroundStyle(.secondary).lineLimit(1)
            }
        }
        .padding(.vertical, 3).help(d.source)
    }
    @ViewBuilder private var icone: some View {
        switch d.etat {
        case .attente: Image(systemName: "clock").foregroundStyle(.secondary)
        case .encours: ProgressView().controlSize(.small)
        case .fini: Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
        case .echec: Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
        case .annule: Image(systemName: "slash.circle").foregroundStyle(.secondary)
        }
    }
    private var detail: String {
        switch d.etat {
        case .attente: return String(localized: "En attente")
        case .encours: return d.page == 0 ? String(localized: "Préparation…") : String(localized: "Page \(d.page) sur \(d.pages)")
        case .fini: return "\(d.pages) page\(d.pages > 1 ? "s" : "") · \(d.date.fr(Calendar.current.isDateInToday(d.date) ? .omitted : .abbreviated))"
        case .echec: return String(localized: "Échec")
        case .annule: return String(localized: "Annulé")
        }
    }
}

struct Actions: View {
    @EnvironmentObject var a: Atelier
    let d: Doc
    var body: some View {
        if d.actif { Button("Annuler") { a.annuler(d) } } else {
            if d.resultatPresent, let s = d.sortie {
                Button(d.genre.estWord ? "Ouvrir dans Word" : "Ouvrir") { NSWorkspace.shared.open(URL(fileURLWithPath: s)) }
                Button("Afficher dans le Finder") { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: s)]) }
            }
            Button("Refaire la conversion") { a.refaire(d) }
            Divider()
            Button("Retirer de l'historique") { a.retirer(d) }
        }
    }
}

struct Accueil: View {
    @EnvironmentObject var a: Atelier
    @AppStorage("plage") private var plage = ""
    @AppStorage("format") private var format = Format.word
    private var plageOK: Bool { plage.isEmpty || plage.range(of: #"^\d+(-\d+)?(,\d+(-\d+)?)*$"#, options: .regularExpression) != nil }
    var body: some View {
        VStack(spacing: 18) {
            Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 110, height: 110)
            Text("Dépose un scan, une photo ou un PDF").font(.title2.bold())
            Text("Son texte devient modifiable.\nTout se passe sur ton Mac, rien n'est envoyé.")
                .multilineTextAlignment(.center).foregroundStyle(.secondary)
            Button { a.choisir(plage: plage) } label: { Text("Choisir un fichier…").padding(.horizontal, 12) }
                .buttonStyle(.borderedProminent).controlSize(.large).disabled(!plageOK)
            VStack(spacing: 5) {
                Picker("Résultat", selection: $format) { ForEach(Format.allCases) { Text($0.titre).tag($0) } }.frame(width: 290)
                Text(format.aide).font(.caption).foregroundStyle(.secondary)
            }
            HStack {
                Text("Pages du PDF").foregroundStyle(.secondary)
                TextField("toutes", text: $plage).textFieldStyle(.roundedBorder).frame(width: 110)
            }
            Text(plageOK ? String(localized: "Laisse vide pour tout lire, ou écris par exemple 1-3,7. S'applique au bouton ci-dessus.") : String(localized: "Écris par exemple 1-3,7"))
                .font(.caption).foregroundStyle(plageOK ? Color.secondary : Color.red)
        }
        .padding(40).frame(maxWidth: .infinity, maxHeight: .infinity)
        .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(style: StrokeStyle(lineWidth: 2, dash: [8, 7])).foregroundStyle(.quaternary).padding(24))
        .onAppear {
            plage = ""
            DispatchQueue.main.async { NSApp.keyWindow?.makeFirstResponder(nil) }   // laisse voir « toutes »
        }
    }
}

struct Detail: View {
    @EnvironmentObject var a: Atelier
    let d: Doc
    @Local private var copie = false
    @Local private var tic = 0

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(d.nom).font(.headline).lineLimit(1).truncationMode(.middle)
                    Text(sousTitre).font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                if d.resultatPresent, let s = d.sortie {
                    Button(copie ? "Copié" : "Copier le texte") {
                        Task {
                            var t = (d.genre.estWord ? Texte.lire(s)?.string : d.genre == .pdf ? nil : try? String(contentsOfFile: s, encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
                            if d.genre == .word || d.genre == .pdf, let p = await a.apercu(d), let u = PDFDocument(url: URL(fileURLWithPath: p))?.string { t = u }
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(t, forType: .string)
                            copie = true
                            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { copie = false }
                        }
                    }
                    Button("Finder") { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: s)]) }
                    Button(d.genre.estWord ? "Ouvrir dans Word" : "Ouvrir") { NSWorkspace.shared.open(URL(fileURLWithPath: s)) }.buttonStyle(.borderedProminent)
                } else if d.actif {
                    Button("Annuler") { a.annuler(d) }
                } else {
                    Button("Refaire") { a.refaire(d) }.buttonStyle(.borderedProminent)
                }
            }
            .padding(14)
            if let m = d.message, d.etat == .fini {
                Label(m, systemImage: "exclamationmark.triangle").font(.callout).foregroundStyle(.orange).padding(.bottom, 10)
            }
            Divider()
            HSplitView {
                panneau("Original") {
                    if FileManager.default.fileExists(atPath: d.source) { Original(chemin: d.source) }
                    else { vide("doc.questionmark", "L'original a été déplacé ou supprimé") }
                }
                panneau(d.genre.titre) { resultat }
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in tic += 1 }
    }

    @ViewBuilder private var resultat: some View {
        if d.actif {
            VStack(spacing: 14) {
                if d.etat == .attente { Text("En attente du document précédent") }
                else if d.page == 0 { ProgressView(); Text("Préparation du moteur…") }
                else {
                    ProgressView(value: Double(d.page - 1), total: Double(max(d.pages, 1))).frame(width: 220)
                    Text("Lecture de la page \(d.page) sur \(d.pages)")
                    Text("Immédiat si le PDF contient déjà du texte, sinon 10 à 20 s par page").font(.caption)
                }
            }
            .foregroundStyle(.secondary).frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if d.resultatPresent, let s = d.sortie {
            Apercu(d: d, chemin: s, version: tic)
        } else if d.etat == .fini { vide("doc.questionmark", "Le résultat a été déplacé ou supprimé") }
        else { vide("exclamationmark.triangle", d.message.map { "\($0)" } ?? "Conversion non terminée") }
    }

    private func panneau<V: View>(_ titre: LocalizedStringKey, @ViewBuilder _ v: () -> V) -> some View {
        VStack(spacing: 0) {
            Text(titre).font(.caption.bold()).foregroundStyle(.secondary).padding(6)
            v().frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .frame(minWidth: 240, maxWidth: .infinity, maxHeight: .infinity)
    }
    private func vide(_ i: String, _ t: LocalizedStringKey) -> some View {
        VStack(spacing: 10) { Image(systemName: i).font(.largeTitle); Text(t).multilineTextAlignment(.center) }
            .foregroundStyle(.secondary).padding().frame(maxWidth: .infinity, maxHeight: .infinity)
    }
    private var sousTitre: String {
        var t = [d.date.fr(.long)]
        if d.etat == .fini { t.append("\(d.pages) page\(d.pages > 1 ? "s" : "")") }
        if !d.plage.isEmpty { t.append("pages \(d.plage)") }
        if let e = d.exactes, e > 0 { t.append(e == d.pages ? String(localized: "texte d'origine, exact") : String(localized: "\(e) pages au texte exact")) }
        if let s = d.duree { t.append(String(localized: "lu en \(Int(s.rounded())) s")) }
        return t.joined(separator: " · ")
    }
}

struct Apercu: View {
    @EnvironmentObject var a: Atelier
    let d: Doc
    let chemin: String
    let version: Int
    @Local private var pdf: String?
    @Local private var fait: Date?
    @Local private var echec = false
    var body: some View {
        Group {
            if let p = pdf { Original(chemin: p).id(fait) }
            else if echec { Texte(chemin: chemin, version: version) }
            else { VStack(spacing: 10) { ProgressView(); Text("Aperçu…").foregroundStyle(.secondary) } }
        }
        .task(id: "\(chemin)\(version)") {
            let m = Atelier.modifie(chemin)
            guard pdf == nil || m != fait else { return }
            guard d.genre.estWord || d.genre == .pdf else { echec = true; return }
            if let p = await a.apercu(d) { fait = m; pdf = p } else { echec = true }
        }
    }
}

struct Original: NSViewRepresentable {
    let chemin: String
    func makeNSView(context: Context) -> PDFView {
        let v = PDFView(); v.autoScales = true
        let u = URL(fileURLWithPath: chemin)
        if u.pathExtension.lowercased() == "pdf" { v.document = PDFDocument(url: u) }
        else if let i = NSImage(contentsOf: u), let p = PDFPage(image: i) {
            let d = PDFDocument(); d.insert(p, at: 0); v.document = d
        }
        return v
    }
    func updateNSView(_ v: PDFView, context: Context) {}
}

struct Texte: NSViewRepresentable {
    let chemin: String
    let version: Int   // change quand l'app redevient active : relit le Word s'il a été corrigé
    static func lire(_ c: String) -> NSAttributedString? {
        if !c.hasSuffix(".docx") { return (try? String(contentsOfFile: c, encoding: .utf8)).map { NSAttributedString(string: $0) } }
        return try? NSAttributedString(url: URL(fileURLWithPath: c), options: [.documentType: NSAttributedString.DocumentType.officeOpenXML], documentAttributes: nil)
    }
    final class Memo { var date: Date? }
    func makeCoordinator() -> Memo { Memo() }
    func makeNSView(context: Context) -> NSScrollView {
        let s = NSTextView.scrollableTextView()
        s.appearance = NSAppearance(named: .aqua)
        if let t = s.documentView as? NSTextView {
            t.isEditable = false; t.backgroundColor = .white
            t.textContainerInset = NSSize(width: 22, height: 20)
        }
        return s
    }
    func updateNSView(_ s: NSScrollView, context: Context) {
        let m = (try? FileManager.default.attributesOfItem(atPath: chemin))?[.modificationDate] as? Date
        guard m == nil || m != context.coordinator.date else { return }
        context.coordinator.date = m
        let t = NSMutableAttributedString(attributedString: Self.lire(chemin) ?? NSAttributedString(string: String(localized: "Aperçu impossible. Ouvre le document dans Word.")))
        let tout = NSRange(location: 0, length: t.length)
        t.addAttribute(.font, value: NSFont.systemFont(ofSize: 13.5), range: tout)
        t.enumerateAttribute(.paragraphStyle, in: tout) { v, zone, _ in
            let p = ((v as? NSParagraphStyle) ?? .default).mutableCopy() as! NSMutableParagraphStyle
            if p.textBlocks.isEmpty { p.paragraphSpacing = 9 }
            t.addAttribute(.paragraphStyle, value: p, range: zone)
        }
        (s.documentView as? NSTextView)?.textStorage?.setAttributedString(t)
    }
}

struct Reglages: View {
    @AppStorage("ouvrirFin") private var ouvrir = false
    @AppStorage("dossierSortie") private var dossier = ""
    var body: some View {
        Form {
            Toggle("Ouvrir le résultat à la fin de chaque conversion", isOn: $ouvrir)
            LabeledContent("Ranger les résultats") {
                HStack {
                    Text(dossier.isEmpty ? String(localized: "À côté de l'original") : (dossier as NSString).abbreviatingWithTildeInPath).lineLimit(1).truncationMode(.middle)
                    Button("Choisir…") {
                        let p = NSOpenPanel(); p.canChooseDirectories = true; p.canChooseFiles = false; p.canCreateDirectories = true
                        if p.runModal() == .OK, let u = p.url { dossier = u.path }
                    }
                    if !dossier.isEmpty { Button("Par défaut") { dossier = "" } }
                }
            }
        }
        .formStyle(.grouped).frame(width: 480)
    }
}

#if ESSAI
// Compilé seulement pour les essais : joue un scénario et dessine la fenêtre dans des PNG.
@MainActor enum Essai {
    static let env = ProcessInfo.processInfo.environment
    static func photo(_ nom: String) {
        guard let v = NSApp.windows.first(where: { $0.isVisible && $0.frame.height > 300 })?.contentView?.superview,
              let r = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { print("pas de fenêtre"); return }
        v.cacheDisplay(in: v.bounds, to: r)
        try? r.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: env["DECALQUE_DONNEES"]! + "/" + nom + ".png"))
    }
    static func vues<T: NSView>(_ t: T.Type, _ v: NSView? = NSApp.windows.first(where: { $0.isVisible && $0.frame.height > 300 })?.contentView) -> [T] {
        guard let v else { return [] }
        return ((v as? T).map { [$0] } ?? []) + v.subviews.flatMap { vues(t, $0) }
    }
    static func controle() {
        for l in vues(NSTableView.self) {
            print("historique :", l.numberOfRows, "lignes, visible", l.visibleRect.size)
            for i in 0..<l.numberOfRows {
                guard let v = l.rowView(atRow: i, makeIfNecessary: true), let b = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { continue }
                v.cacheDisplay(in: v.bounds, to: b)
                try? b.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: env["DECALQUE_DONNEES"]! + "/ligne\(i).png"))
            }
        }
        for v in vues(PDFView.self) {
            print(v.document?.documentURL?.lastPathComponent ?? "image")
            print("original :", v.document?.pageCount ?? 0, "pages, échelle", v.scaleFactor, "visibles", v.visiblePages.count, v.bounds.size)
        }
    }
    static func pause(_ s: Double) async { try? await Task.sleep(nanoseconds: UInt64(s * 1e9)) }
    /// Outils PDF sur des fichiers fabriqués ici.
    static func outils() {
        let t = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString); try? FileManager.default.createDirectory(at: t, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: t) }
        func ok(_ n: String, _ c: Bool) { print(c ? "OK " : "KO ", n) }
        func fabriquer(_ n: String, _ pages: Int, _ o: [PDFDocumentWriteOption: Any] = [:]) -> URL {
            let d = PDFDocument(), u = t.appendingPathComponent(n + ".pdf")
            for i in 0..<pages {
                let im = NSImage(size: NSSize(width: 200 + 10 * i, height: 300), flipped: false) { r in NSColor.white.setFill(); r.fill(); NSColor.red.setFill(); NSRect(x: 5, y: 5, width: 50, height: 50).fill(); return true }
                d.insert(PDFPage(image: im)!, at: i)
            }
            d.write(to: u, withOptions: o); return u
        }
        let a = fabriquer("a", 3), b = fabriquer("b", 2), l = fabriquer("verrou", 1, [.userPasswordOption: "essai", .ownerPasswordOption: "essai2"])
        let avant = try? Data(contentsOf: a)
        func large(_ u: URL?, _ i: Int) -> Int { Int(PDFDocument(url: u!)!.page(at: i)!.bounds(for: .mediaBox).width) }
        let f = try? OutilsPDF.fusionner([a, b], vers: t); ok("fusion : 5 pages", f.flatMap { PDFDocument(url: $0)?.pageCount } == 5)
        let e = try? OutilsPDF.extraire(a, "3,1-2", vers: t); ok("extraction dans l'ordre demandé", large(e, 0) == large(a, 2) && large(e, 1) == large(a, 0) && PDFDocument(url: e!)?.pageCount == 3)
        let p = try? OutilsPDF.pivoter(a, vers: t); ok("rotation", p.flatMap { PDFDocument(url: $0)?.page(at: 1)?.rotation } == 90)
        for s in ["0", "4", "2-1", "a", "", "1-", "1-2-3"] { ok("pages refusées « \(s) »", (try? OutilsPDF.pages(s, total: 3)) == nil) }
        do { _ = try OutilsPDF.fusionner([a, l], vers: t); ok("PDF verrouillé refusé", false) } catch { ok("PDF verrouillé refusé : \(error.localizedDescription)", true) }
        let f2 = try? OutilsPDF.fusionner([a, b], vers: t); ok("n'écrase jamais", f2 != nil && f2 != f)
        ok("original intact", (try? Data(contentsOf: a)) == avant)
        let bruit = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 2400, pixelsHigh: 3000, bitsPerSample: 8, samplesPerPixel: 3, hasAlpha: false, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 7200, bitsPerPixel: 24)!
        for i in 0..<(7200 * 3000) { bruit.bitmapData![i] = UInt8(truncatingIfNeeded: (i / 7200 + i % 7200) / 40 + Int.random(in: 0...20)) }
        let im = NSImage(size: NSSize(width: 595, height: 744)); im.addRepresentation(bruit)
        let g = t.appendingPathComponent("gros.pdf"), dg = PDFDocument(); dg.insert(PDFPage(image: im)!, at: 0); dg.write(to: g)
        let al = try? OutilsPDF.alleger(g, vers: t); ok("allègement \(OutilsPDF.taille(g) / 1000) ko -> \(((al ?? nil).map(OutilsPDF.taille) ?? 0) / 1000) ko", (al ?? nil) != nil)
        let deja = (al ?? nil).flatMap { try? OutilsPDF.alleger($0, vers: t) } ?? nil; ok("déjà léger : aucun fichier créé", deja == nil && !FileManager.default.fileExists(atPath: t.appendingPathComponent("gros - allégé - allégé.pdf").path))
    }
    static func lancer(_ a: Atelier) {
        if env["ESSAI_OUTILS"] != nil {
            outils()
            Task { @MainActor in
                await pause(1.5); photo("accueil"); a.outils = true; a.selection = nil
                a.fichiersOutils = (env["ESSAI_LISTE"] ?? "").split(separator: ":").map { URL(fileURLWithPath: String($0)) }
                await pause(1.5); photo("outils"); NSApp.terminate(nil)
            }
            return
        }
        guard let f = env["ESSAI_FICHIER"] else { return }
        if env["ESSAI_SOMBRE"] != nil { NSApp.appearance = NSAppearance(named: .darkAqua) }
        Task { @MainActor in
            await pause(2); photo("accueil")
            let avant = a.docs.count
            a.ajouter([URL(fileURLWithPath: f)]); await pause(6); photo("encours")
            let d = a.docs[0]; print("avant annulation", d.etat, d.page, d.pages)
            a.annuler(d); await pause(2); print("annulé", a.docs[0].etat, a.docs[0].sortie ?? "sans sortie")
            a.refaire(a.docs[0]); await pause(1); print("refait", a.docs[0].etat, a.docs.count - avant)
            while a.docs.contains(where: { $0.actif }) { await pause(0.5) }
            await pause(6); print("fin", a.docs[0].etat); photo("fini"); controle()
            a.retirer(a.docs[1]); print("retiré", a.docs.count - avant)
            a.ajouter([URL(fileURLWithPath: "/etc/hosts")]); print("refus", a.alerte ?? "aucun"); a.alerte = nil
            NSApp.terminate(nil)
        }
    }
}
#endif
