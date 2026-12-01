import SwiftUI

/// 首頁「你想住哪裡」的兩段式選單：先選縣市，再選行政區。
/// 對齊手機版網頁 `HomeDistrictPicker` 的行為，但改用原生 sheet 呈現。
struct HomeDistrictPicker: View {
    @Binding var selection: String?
    let availableDistricts: [String]

    @Environment(\.dismiss) private var dismiss
    @State private var city: String?

    init(selection: Binding<String?>, availableDistricts: [String]) {
        _selection = selection
        self.availableDistricts = availableDistricts
        #if DEBUG
        if let city = UserDefaults.standard.string(forKey: "WOWDistrictPickerCity") {
            _city = State(initialValue: city)
        }
        #endif
    }

    private var catalog: [(city: String, districts: [String])] {
        HomeDistrictCatalog.filtered(available: availableDistricts)
    }

    var body: some View {
        NavigationStack {
            Group {
                if let city, let group = catalog.first(where: { $0.city == city }) {
                    districtGrid(city: group.city, districts: group.districts)
                } else {
                    cityList
                }
            }
            .background(WOWTheme.background.ignoresSafeArea())
            .navigationTitle(city ?? "你想住哪裡？")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    if city != nil {
                        Button("重新選擇縣市") {
                            self.city = nil
                        }
                    } else {
                        Button("取消") {
                            dismiss()
                        }
                    }
                }
                if selection != nil {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("清除") {
                            selection = nil
                            dismiss()
                        }
                    }
                }
            }
        }
    }

    // MARK: - 縣市

    private var cityList: some View {
        List {
            Section {
                Button {
                    selection = nil
                    dismiss()
                } label: {
                    HStack(spacing: WOWSpacing.sm) {
                        Image(systemName: "globe.asia.australia")
                            .foregroundStyle(WOWTheme.accent)
                            .frame(width: 24)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("不限地區")
                                .font(.subheadline.weight(.medium))
                                .foregroundStyle(WOWTheme.title)
                            Text("看全部房源")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                        Spacer()
                    }
                    .padding(.vertical, 4)
                }
                .buttonStyle(.plain)
            }

            Section("選擇縣市") {
                ForEach(catalog, id: \.city) { group in
                    Button {
                        city = group.city
                    } label: {
                        HStack {
                            Text(group.city)
                                .font(.subheadline.weight(.medium))
                                .foregroundStyle(WOWTheme.title)
                            Spacer()
                            Text("\(group.districts.count) 區")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                            Image(systemName: "chevron.right")
                                .font(.caption.weight(.semibold))
                                .foregroundStyle(.secondary)
                        }
                        .padding(.vertical, 4)
                    }
                    .buttonStyle(.plain)
                }
            }
        }
        .scrollContentBackground(.hidden)
    }

    // MARK: - 行政區

    private func districtGrid(city: String, districts: [String]) -> some View {
        ScrollView {
            LazyVGrid(columns: columns, spacing: WOWSpacing.sm) {
                ForEach(districts, id: \.self) { district in
                    Button {
                        selection = district
                        dismiss()
                    } label: {
                        HStack(spacing: 6) {
                            Text(district)
                                .font(.subheadline.weight(.medium))
                                .lineLimit(1)
                            Spacer(minLength: 0)
                            if selection == district {
                                Image(systemName: "checkmark")
                                    .font(.caption.weight(.bold))
                                    .foregroundStyle(WOWColor.forest)
                            }
                        }
                        .foregroundStyle(WOWTheme.title)
                        .padding(.horizontal, 14)
                        .padding(.vertical, 14)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(
                            selection == district ? WOWColor.gold.opacity(0.35) : WOWTheme.card,
                            in: RoundedRectangle(cornerRadius: 14, style: .continuous)
                        )
                        .overlay(
                            RoundedRectangle(cornerRadius: 14, style: .continuous)
                                .stroke(WOWTheme.border, lineWidth: 1)
                        )
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(WOWSpacing.md)
        }
    }

    private var columns: [GridItem] {
        [
            GridItem(.flexible(), spacing: WOWSpacing.sm),
            GridItem(.flexible(), spacing: WOWSpacing.sm),
        ]
    }
}

#Preview {
    HomeDistrictPicker(selection: .constant(nil), availableDistricts: [])
}
