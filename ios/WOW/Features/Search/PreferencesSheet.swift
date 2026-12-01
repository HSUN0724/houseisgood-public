import SwiftUI

/// 個人化排名偏好：勾選的順序就是權重順序。
struct PreferencesSheet: View {
    let initial: SearchPreferences
    let onApply: (SearchPreferences) -> Void

    @State private var preferences: SearchPreferences
    @Environment(\.dismiss) private var dismiss

    init(preferences: SearchPreferences, onApply: @escaping (SearchPreferences) -> Void) {
        _preferences = State(initialValue: preferences)
        self.initial = preferences
        self.onApply = onApply
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ForEach(PriorityCatalog.all) { option in
                        row(option)
                    }
                } footer: {
                    Text("勾選順序由上而下代表權重；越上面的條件影響越大。最多 8 項。")
                }
            }
            .navigationTitle("排名偏好")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("清除") {
                        preferences = SearchPreferences()
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button("套用") {
                        onApply(preferences)
                        dismiss()
                    }
                    .fontWeight(.semibold)
                }
            }
        }
        .presentationDetents([.large])
    }

    private func row(_ option: PriorityOption) -> some View {
        let index = preferences.priorities.firstIndex { $0.key == option.key }

        return VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: WOWSpacing.sm) {
                Image(systemName: index == nil ? "circle" : "checkmark.circle.fill")
                    .font(.title3)
                    .foregroundStyle(index == nil ? Color.secondary : WOWTheme.accent)

                VStack(alignment: .leading, spacing: 2) {
                    Text(option.label)
                        .font(.subheadline.weight(.medium))
                    Text(option.hint)
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }

                Spacer()

                if let index {
                    Text("\(index + 1)")
                        .font(.caption2.weight(.bold))
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(WOWTheme.accent.opacity(0.18), in: Capsule())
                        .foregroundStyle(WOWTheme.title)
                }
            }
            .contentShape(Rectangle())
            .onTapGesture { toggle(option) }

            if index != nil, option.kind != .boolean, !option.thresholds.isEmpty {
                thresholdMenu(option)
                    .padding(.leading, 32)
            }
        }
        .padding(.vertical, 2)
    }

    private func thresholdMenu(_ option: PriorityOption) -> some View {
        let current = preferences.priorities.first { $0.key == option.key }?.threshold
            ?? option.defaultThreshold
            ?? option.thresholds.first
            ?? 0

        return Menu {
            ForEach(option.thresholds, id: \.self) { value in
                Button {
                    setThreshold(value, for: option.key)
                } label: {
                    if value == current {
                        Label(option.thresholdLabel(value), systemImage: "checkmark")
                    } else {
                        Text(option.thresholdLabel(value))
                    }
                }
            }
        } label: {
            HStack(spacing: 4) {
                Text(option.thresholdLabel(current))
                Image(systemName: "chevron.down").font(.caption2)
            }
            .font(.caption)
            .padding(.horizontal, 10)
            .padding(.vertical, 5)
            .background(WOWTheme.card, in: Capsule())
            .overlay(Capsule().stroke(WOWTheme.border, lineWidth: 1))
            .foregroundStyle(WOWTheme.title)
        }
    }

    private func toggle(_ option: PriorityOption) {
        if let index = preferences.priorities.firstIndex(where: { $0.key == option.key }) {
            preferences.priorities.remove(at: index)
            return
        }
        guard preferences.priorities.count < 8 else { return }
        preferences.priorities.append(
            PriorityCondition(key: option.key, threshold: option.defaultThreshold)
        )
    }

    private func setThreshold(_ value: Int, for key: String) {
        guard let index = preferences.priorities.firstIndex(where: { $0.key == key }) else { return }
        preferences.priorities[index].threshold = value
    }
}

#Preview {
    PreferencesSheet(preferences: SearchPreferences()) { _ in }
}
