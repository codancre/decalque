// Copyright (C) 2026 Codancre (@itswinancher) · SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI
import PDFKit
import Quartz
import UniformTypeIdentifiers

/// Outils PDF : rien que PDFKit, sans modèle ni réseau. Les originaux ne sont jamais modifiés.
enum OutilsPDF {
    struct Erreur: LocalizedError { let errorDescription: String?; init(_ m: String) { errorDescription = m } }

    static func ouvrir(_ u: URL) throws -> PDFDocument {
        if UTType(filenameExtension: u.pathExtension)?.conforms(to: .image) == true {
            guard let i = NSImage(contentsOf: u), let p = PDFPage(image: i) else { throw Erreur(String(localized: "Image illisible : \(u.lastPathComponent)")) }
            let d = PDFDocument(); d.insert(p, at: 0); return d
        }
        guard let d = PDFDocument(url: u) else { throw Erreur(String(localized: "PDF illisible : \(u.lastPathComponent)")) }
        guard !d.isLocked else { throw Erreur(String(localized: "Protégé par un mot de passe : \(u.lastPathComponent)")) }
        guard d.allowsDocumentAssembly || d.allowsDocumentChanges || !d.isEncrypted else { throw Erreur(String(localized: "L'auteur de ce PDF interdit de le modifier : \(u.lastPathComponent)")) }
        return d
    }

    static func libre(_ dossier: URL, _ nom: String) -> URL {
        var u = dossier.appendingPathComponent(nom + ".pdf"), n = 2
        while FileManager.default.fileExists(atPath: u.path) { u = dossier.appendingPathComponent("\(nom) \(n).pdf"); n += 1 }
        return u
    }

    /// « 1-3,7 » → numéros de pages, dans l'ordre demandé.
    static func pages(_ s: String, total: Int) throws -> [Int] {
        var r: [Int] = []
        for bout in s.replacingOccurrences(of: " ", with: "").split(separator: ",") {
            let b = bout.split(separator: "-", omittingEmptySubsequences: false).map { Int($0) }
            guard (1...2).contains(b.count), let d = b[0], let f = b.last!, d >= 1, d <= f, f <= total
            else { throw Erreur(String(localized: "Pages attendues entre 1 et \(total), par exemple 1-3,7")) }
            r += d...f
        }
        guard !r.isEmpty else { throw Erreur(String(localized: "Indique les pages, par exemple 1-3,7")) }
        return r
    }

    private static func ecrire(_ d: PDFDocument, _ u: URL, _ o: [PDFDocumentWriteOption: Any] = [:]) throws -> URL {
        guard d.pageCount > 0, d.write(to: u, withOptions: o) else { throw Erreur(String(localized: "Écriture impossible dans \(u.deletingLastPathComponent().lastPathComponent)")) }
        return u
    }
    private static func nom(_ u: URL) -> String { u.deletingPathExtension().lastPathComponent }

    static func fusionner(_ l: [URL], vers: URL) throws -> URL {
        let r = PDFDocument()
        for u in l {
            let d = try ouvrir(u)
            for i in 0..<d.pageCount { if let p = d.page(at: i)?.copy() as? PDFPage { r.insert(p, at: r.pageCount) } }
        }
        return try ecrire(r, libre(vers, String(localized: "\(nom(l[0])) - fusion")))
    }

    static func extraire(_ u: URL, _ s: String, vers: URL) throws -> URL {
        let d = try ouvrir(u), r = PDFDocument()
        for n in try pages(s, total: d.pageCount) { if let p = d.page(at: n - 1)?.copy() as? PDFPage { r.insert(p, at: r.pageCount) } }
        return try ecrire(r, libre(vers, String(localized: "\(nom(u)) - extrait")))
    }

    static func pivoter(_ u: URL, vers: URL) throws -> URL {
        let d = try ouvrir(u)
        for i in 0..<d.pageCount { if let p = d.page(at: i) { p.rotation = (p.rotation + 90) % 360 } }
        return try ecrire(d, libre(vers, String(localized: "\(nom(u)) - pivoté")))
    }

    /// Images ramenées à 150 points par pouce, le texte reste du texte ; nil si le résultat n'est pas plus petit d'au moins 5 %.
    static func alleger(_ u: URL, vers: URL) throws -> URL? {
        let d = try ouvrir(u)
        let images: [String: Any] = ["Compression Quality": 0.6, "ImageCompression": "ImageJPEGCompress",
                                     "ImageScaleSettings": ["ImageResolution": 150, "ImageScaleInterpolate": 3, "ImageSizeMax": 0, "ImageSizeMin": 128]]
        guard let q = QuartzFilter(properties: ["FilterType": 1, "Name": "Décalque", "Domains": ["Applications": true], "FilterData": ["ColorSettings": ["ImageSettings": images]]])
        else { return nil }
        let r = try ecrire(d, libre(vers, String(localized: "\(nom(u)) - allégé")), [PDFDocumentWriteOption(rawValue: "QuartzFilter"): q])
        if taille(r) * 100 > taille(u) * 95 { try? FileManager.default.removeItem(at: r); return nil }
        return r
    }
    static func taille(_ u: URL) -> Int { (try? u.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0 }
}

struct VueOutils: View {
    enum Action: String, CaseIterable, Identifiable {
        case fusionner, extraire, alleger, pivoter
        var id: Self { self }
        var titre: LocalizedStringKey {
            switch self { case .fusionner: "Fusionner"; case .extraire: "Extraire des pages"; case .alleger: "Alléger"; case .pivoter: "Pivoter" }
        }
        var aide: LocalizedStringKey {
            switch self {
            case .fusionner: "Réunit les fichiers en un seul PDF, dans l'ordre de la liste. Glisse les lignes pour changer l'ordre."
            case .extraire: "Crée un PDF avec les pages choisies, dans l'ordre écrit."
            case .alleger: "Recompresse les images. Les photos perdent un peu de finesse."
            case .pivoter: "Tourne toutes les pages d'un quart de tour vers la droite."
            }
        }
        var icone: String { switch self { case .fusionner: "doc.on.doc"; case .extraire: "scissors"; case .alleger: "arrow.down.right.and.arrow.up.left"; case .pivoter: "rotate.right" } }
    }
    @Binding var fichiers: [URL]
    @AppStorage("dossierSortie") private var dossier = ""
    @Local private var action = Action.fusionner
    @Local private var pages = ""
    @Local private var occupe = false
    @Local private var bilan: String?
    @Local private var erreur = false
    @Local private var faits: [URL] = []

    private var pret: Bool { !occupe && (action == .fusionner ? fichiers.count > 1 : !fichiers.isEmpty) && (action != .extraire || !pages.isEmpty) }

    var body: some View {
        VStack(spacing: 14) {
            Picker("Outil", selection: $action) { ForEach(Action.allCases) { Label($0.titre, systemImage: $0.icone).tag($0) } }
                .pickerStyle(.segmented).labelsHidden().frame(maxWidth: 520)
            Text(action.aide).font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center)
            List {
                ForEach(fichiers, id: \.self) { u in
                    HStack {
                        Image(systemName: u.pathExtension.lowercased() == "pdf" ? "doc.richtext" : "photo").foregroundStyle(.secondary)
                        Text(u.lastPathComponent).lineLimit(1).truncationMode(.middle)
                        Spacer()
                        Text(Int64(OutilsPDF.taille(u)), format: .byteCount(style: .file)).font(.caption).foregroundStyle(.secondary)
                        Button { fichiers.removeAll { $0 == u } } label: { Image(systemName: "xmark.circle.fill") }
                            .buttonStyle(.plain).foregroundStyle(.tertiary).help("Retirer de la liste").accessibilityLabel("Retirer de la liste")
                    }
                }
                .onMove { fichiers.move(fromOffsets: $0, toOffset: $1) }
            }
            .overlay { if fichiers.isEmpty { Text("Dépose ici des PDF ou des images").foregroundStyle(.secondary).allowsHitTesting(false) } }
            .clipShape(RoundedRectangle(cornerRadius: 10))
            HStack {
                Button("Ajouter…") {
                    let p = NSOpenPanel(); p.allowedContentTypes = Atelier.types; p.allowsMultipleSelection = true
                    if p.runModal() == .OK { fichiers += p.urls.filter { !fichiers.contains($0) } }
                }
                if !fichiers.isEmpty { Button("Tout retirer") { fichiers = []; bilan = nil } }
                Spacer()
                if action == .extraire { TextField("ex. 1-3,7", text: $pages).textFieldStyle(.roundedBorder).frame(width: 110) }
                if occupe { ProgressView().controlSize(.small) }
                Button { lancer() } label: { Text(action.titre).padding(.horizontal, 8) }.buttonStyle(.borderedProminent).disabled(!pret).keyboardShortcut(.defaultAction)
            }
            if let b = bilan {
                HStack {
                    Label(b, systemImage: erreur ? "exclamationmark.triangle.fill" : "checkmark.circle.fill").foregroundStyle(erreur ? .orange : .green)
                    if !faits.isEmpty { Button("Finder") { NSWorkspace.shared.activateFileViewerSelecting(faits) } }
                }
            }
        }
        .padding(24)
        .onChange(of: action) { bilan = nil }
    }

    private func lancer() {
        let l = fichiers, a = action, s = pages, d = dossier.isEmpty ? nil : URL(fileURLWithPath: dossier)
        occupe = true; bilan = nil; faits = []
        Task.detached {
            var r: [URL] = [], notes: [String] = [], rate = false
            do {
                if a == .fusionner { r = [try OutilsPDF.fusionner(l, vers: d ?? l[0].deletingLastPathComponent())] }
                else {
                    for u in l {
                        let v = d ?? u.deletingLastPathComponent()
                        switch a {
                        case .extraire: r.append(try OutilsPDF.extraire(u, s, vers: v))
                        case .pivoter: r.append(try OutilsPDF.pivoter(u, vers: v))
                        default:
                            if let f = try OutilsPDF.alleger(u, vers: v) {
                                r.append(f)
                                let av = Int64(OutilsPDF.taille(u)).formatted(.byteCount(style: .file)), ap = Int64(OutilsPDF.taille(f)).formatted(.byteCount(style: .file))
                                notes.append("\(av) → \(ap)")
                            } else { notes.append(String(localized: "\(u.lastPathComponent) est déjà léger")) }
                        }
                    }
                }
                if notes.isEmpty { notes = r.map(\.lastPathComponent) }
            } catch { notes.append(error.localizedDescription); rate = true }
            let (fr, fn, fe) = (r, notes.joined(separator: " · "), rate)
            await MainActor.run { faits = fr; bilan = fn; erreur = fe; occupe = false }
        }
    }
}
