import SwiftUI

struct FilterSheet: View {
    let meta: Meta?
    let onApply: (SearchCriteria) -> Void

    @State private var draft: SearchCriteria
    @State private var rentMinText: String
    @State private var rentMaxText: String
    @State private var areaMinText: String
    @State private var areaMaxText: String
    @Environment(\.dismiss) private var dismiss

    init(criteria: SearchCriteria, meta: Meta?, onApply: @escaping (SearchCriteria) -> Void) {
        _draft = State(initialValue: criteria)
        _rentMinText = State(initialValue: criteria.rentMin.map(String.init) ?? "")
        _rentMaxText = State(initialValue: criteria.rentMax.map(String.init) ?? "")
        _areaMinText = State(initialValue: criteria.areaMin.map { Self.trim($0) } ?? "")
        _areaMaxText = State(initialValue: criteria.areaMax.map { Self.trim($0) } ?? "")
        self.meta = meta
        self.onApply = onApply
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: WOWSpacing.lg) {
                    rentSection
                    typeSection
                    districtSection
                    roomsSection
                    areaSection
                    renovationSection
                    equipmentSection
                }
                .padding(WOWSpacing.md)
            }
            .background(WOWTheme.background.ignoresSafeArea())
            .navigationTitle("篩選")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("清除") {
                        var reset = SearchCriteria()
                        reset.keywords = draft.keywords
                        reset.sortBy = draft.sortBy
                        draft = reset
                        rentMinText = ""; rentMaxText = ""
                        areaMinText = ""; areaMaxText = ""
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button("套用") {
                        apply()
                    }
                    .fontWeight(.semibold)
                }
            }
        }
        .presentationDetents([.large])
    }

    // MARK: - Sections

    private var rentSection: some View {
        section("租金（元／月）") {
            HStack(spacing: WOWSpacing.sm) {
                numberField("最低", text: $rentMinText)
                Text("–").foregroundStyle(.secondary)
                numberField("最高", text: $rentMaxText)
            }
        }
    }

    private var typeSection: some View {
        section("房屋類型") {
            chipFlow {
                ForEach(sortedTypes, id: \.key) { key, label in
                    Chip(label: label, state: draft.rentalTypes.contains(key) ? .on : .off) {
                        if let index = draft.rentalTypes.firstIndex(of: key) {
                            draft.rentalTypes.remove(at: index)
                        } else {
                            draft.rentalTypes.append(key)
                        }
                    }
                }
            }
        }
    }

    private var districtSection: some View {
        section("行政區") {
            chipFlow {
                ForEach(meta?.districts ?? [], id: \.self) { district in
                    Chip(label: district, state: draft.districts.contains(district) ? .on : .off) {
                        if let index = draft.districts.firstIndex(of: district) {
                            draft.districts.remove(at: index)
                        } else {
                            draft.districts.append(district)
                        }
                    }
                }
            }
        }
    }

    private var roomsSection: some View {
        section("房型") {
            HStack(spacing: WOWSpacing.sm) {
                roomMenu("房", selection: $draft.bedrooms)
                roomMenu("廳", selection: $draft.livingRooms)
                roomMenu("衛", selection: $draft.bathrooms)
            }
        }
    }

    private var areaSection: some View {
        section("坪數") {
            HStack(spacing: WOWSpacing.sm) {
                numberField("最低", text: $areaMinText, decimal: true)
                Text("–").foregroundStyle(.secondary)
                numberField("最高", text: $areaMaxText, decimal: true)
            }
        }
    }

    private var renovationSection: some View {
        section("裝潢等級") {
            if let tiers = meta?.renovationTiers, !tiers.isEmpty {
                chipFlow {
                    ForEach(tiers.sorted { $0.key < $1.key }, id: \.key) { key, label in
                        Chip(label: label, state: draft.renovationTiers.contains(key) ? .on : .off) {
                            if let index = draft.renovationTiers.firstIndex(of: key) {
                                draft.renovationTiers.remove(at: index)
                            } else {
                                draft.renovationTiers.append(key)
                            }
                        }
                    }
                }
            } else {
                Text("沒有裝潢資料")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private var equipmentSection: some View {
        section("設備（點一下：必要 → 加分 → 不限）") {
            if let amenities = meta?.amenities, !amenities.isEmpty {
                Text("公共設備").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                chipFlow {
                    ForEach(amenities.sorted { $0.key < $1.key }, id: \.key) { key, label in
                        Chip(label: label, state: chipState(for: key, in: draft.amenities), roleStyle: true) {
                            cycle(key: key, list: &draft.amenities)
                        }
                    }
                }
            }
            if let furniture = meta?.furniture, !furniture.isEmpty {
                Text("家具／衛浴").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                    .padding(.top, WOWSpacing.sm)
                chipFlow {
                    ForEach(furniture.sorted { $0.key < $1.key }, id: \.key) { key, label in
                        Chip(label: label, state: chipState(for: key, in: draft.furniture), roleStyle: true) {
                            cycle(key: key, list: &draft.furniture)
                        }
                    }
                }
            }
        }
    }

    // MARK: - Helpers

    private func section<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: WOWSpacing.sm) {
            Text(title)
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(WOWTheme.title)
            content()
        }
    }

    private func chipFlow<Content: View>(@ViewBuilder content: () -> Content) -> some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 78), spacing: WOWSpacing.sm)], alignment: .leading, spacing: WOWSpacing.sm) {
            content()
        }
    }

    private func numberField(_ placeholder: String, text: Binding<String>, decimal: Bool = false) -> some View {
        TextField(placeholder, text: text)
            .keyboardType(decimal ? .decimalPad : .numberPad)
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .background(WOWTheme.card, in: RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous)
                    .stroke(WOWTheme.border, lineWidth: 1)
            )
            .font(.subheadline)
    }

    private func roomMenu(_ title: String, selection: Binding<Int?>) -> some View {
        Menu {
            Button("不限") { selection.wrappedValue = nil }
            ForEach(1...5, id: \.self) { value in
                Button("\(value) \(title)") { selection.wrappedValue = value }
            }
        } label: {
            HStack(spacing: 4) {
                Text(selection.wrappedValue.map { "\($0) \(title)" } ?? "不限 \(title)")
                Image(systemName: "chevron.down").font(.caption2)
            }
            .font(.subheadline)
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity)
            .background(WOWTheme.card, in: RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous)
                    .stroke(WOWTheme.border, lineWidth: 1)
            )
            .foregroundStyle(WOWTheme.title)
        }
    }

    private var sortedTypes: [(key: Int, label: String)] {
        (meta?.rentalTypes ?? [:])
            .compactMap { key, value in Int(key).map { (key: $0, label: value) } }
            .sorted { $0.key < $1.key }
    }

    private func chipState(for key: String, in list: [SearchCriteria.Condition]) -> Chip.State {
        guard let role = list.first(where: { $0.label == key })?.role else { return .off }
        return role == .required ? .required : .preferred
    }

    private func cycle(key: String, list: inout [SearchCriteria.Condition]) {
        guard let index = list.firstIndex(where: { $0.label == key }) else {
            list.append(.init(label: key, role: .required))
            return
        }
        switch list[index].role {
        case .required:
            list[index].role = .preferred
        case .preferred:
            list.remove(at: index)
        }
    }

    private func apply() {
        draft.rentMin = Int(rentMinText.trimmingCharacters(in: .whitespaces))
        draft.rentMax = Int(rentMaxText.trimmingCharacters(in: .whitespaces))
        draft.areaMin = Double(areaMinText.trimmingCharacters(in: .whitespaces))
        draft.areaMax = Double(areaMaxText.trimmingCharacters(in: .whitespaces))
        onApply(draft)
        dismiss()
    }

    private static func trim(_ value: Double) -> String {
        value == value.rounded() ? String(Int(value)) : String(value)
    }
}

/// 篩選用的膠囊按鈕。
struct Chip: View {
    enum State { case off, on, required, preferred }

    let label: String
    let state: State
    var roleStyle = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 4) {
                Text(label)
                    .lineLimit(1)
                if roleStyle {
                    switch state {
                    case .required: Text("必要").font(.system(size: 9, weight: .bold))
                    case .preferred: Text("加分").font(.system(size: 9, weight: .bold))
                    default: EmptyView()
                    }
                }
            }
            .font(.caption)
            .padding(.horizontal, 10)
            .padding(.vertical, 7)
            .frame(maxWidth: .infinity)
            .background(background, in: Capsule())
            .overlay(Capsule().stroke(border, lineWidth: 1))
            .foregroundStyle(foreground)
        }
        .buttonStyle(.plain)
    }

    private var background: Color {
        switch state {
        case .off: return WOWTheme.card
        case .on, .required: return WOWColor.forest
        case .preferred: return WOWColor.gold.opacity(0.35)
        }
    }

    private var border: Color {
        switch state {
        case .off: return WOWTheme.border
        case .on, .required: return WOWColor.forest
        case .preferred: return WOWColor.gold
        }
    }

    private var foreground: Color {
        switch state {
        case .off: return WOWTheme.title
        case .on, .required: return WOWColor.cream
        case .preferred: return WOWTheme.title
        }
    }
}
