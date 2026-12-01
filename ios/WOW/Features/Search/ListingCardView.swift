import SwiftUI

/// 搜尋結果與首頁共用的房源卡片。
struct ListingCardView: View {
    let card: ListingCard
    var showsFavoriteButton = true

    @State private var session = SessionStore.shared
    @State private var favorites = FavoritesStore.shared
    @State private var isToggling = false

    var body: some View {
        ZStack(alignment: .topTrailing) {
            NavigationLink(value: card.id) {
                content
            }
            .buttonStyle(.plain)

            if showsFavoriteButton, session.isLoggedIn {
                favoriteButton
                    .padding(8)
            }
        }
    }

    private var content: some View {
        VStack(alignment: .leading, spacing: 6) {
            image

            HStack(alignment: .firstTextBaseline, spacing: 2) {
                Text("NT$ \(card.rent.formatted())")
                    .font(.headline)
                    .foregroundStyle(WOWTheme.title)
                Text("/ 月")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            .lineLimit(1)

            // 固定保留兩行，讓同列卡片的底部對齊。
            Text(card.title ?? "（無標題）")
                .font(.subheadline.weight(.medium))
                .lineLimit(2, reservesSpace: true)
                .multilineTextAlignment(.leading)
                .foregroundStyle(.primary)

            Text("\(card.district)・\(card.rentalType)")
                .font(.caption)
                .foregroundStyle(.secondary)
                .lineLimit(1)

            // 以下兩列即使沒有資料也保留高度，避免同列卡片高低不一。
            HStack(spacing: 6) {
                Text(card.layoutText.isEmpty ? " " : card.layoutText)
                if let area = card.areaPing {
                    Text(String(format: "%.1f 坪", area))
                }
            }
            .font(.caption2)
            .foregroundStyle(.secondary)
            .lineLimit(1)

            Text(card.mrtDistanceM.map { "捷運 \($0) m" } ?? " ")
                .font(.caption2)
                .foregroundStyle(
                    (card.mrtDistanceM ?? .max) <= 500 ? WOWTheme.accent : .secondary
                )
                .lineLimit(1)
        }
        .padding(WOWSpacing.sm)
        .frame(maxWidth: .infinity, alignment: .leading)
        .wowCard()
    }

    private var image: some View {
        Color.clear
            .aspectRatio(4.0 / 3.0, contentMode: .fit)
            .overlay {
                // `AsyncImage(url: nil)` 的 phase 會一直是 `.empty`，若在這裡放
                // ProgressView 就會永遠轉圈；沒有圖片時直接顯示佔位圖。
                if let url = card.imageURL {
                    AsyncImage(url: url) { phase in
                        switch phase {
                        case .success(let image):
                            image.resizable().scaledToFill()
                        case .failure:
                            imagePlaceholder
                        case .empty:
                            ZStack {
                                imagePlaceholder
                                ProgressView()
                            }
                        @unknown default:
                            imagePlaceholder
                        }
                    }
                } else {
                    imagePlaceholder
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous))
            .overlay(alignment: .topLeading) {
                if let rank = card.rank {
                    Text("推薦 \(Int(rank.finalScore.rounded()))")
                        .font(.caption2.weight(.bold))
                        .padding(.horizontal, 7)
                        .padding(.vertical, 3)
                        .background(WOWColor.gold, in: Capsule())
                        .foregroundStyle(WOWColor.forest)
                        .padding(6)
                }
            }
    }

    private var imagePlaceholder: some View {
        ZStack {
            WOWColor.gold.opacity(0.15)
            Image(systemName: "house")
                .font(.title2)
                .foregroundStyle(WOWColor.forest.opacity(0.25))
        }
    }

    private var favoriteButton: some View {
        Button {
            guard !isToggling else { return }
            isToggling = true
            Task {
                defer { isToggling = false }
                try? await favorites.toggle(card)
            }
        } label: {
            Image(systemName: favorites.isFavorite(card.id) ? "heart.fill" : "heart")
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(favorites.isFavorite(card.id) ? WOWColor.gold : WOWTheme.title)
                .padding(8)
                .background(.ultraThinMaterial, in: Circle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(favorites.isFavorite(card.id) ? "取消收藏" : "加入收藏")
    }
}

#Preview {
    NavigationStack {
        ListingCardView(
            card: ListingCard(
                id: 1,
                title: "大安森林公園旁 採光兩房",
                rent: 32000,
                kind: 1,
                rentalType: "整層住家",
                district: "大安區",
                areaPing: 24.5,
                bedrooms: 2,
                livingRooms: 1,
                bathrooms: 1,
                floor: 5,
                totalFloor: 12,
                mrtDistanceM: 320,
                busDistanceM: 80,
                imageUrl: nil,
                imageCount: 8,
                sourceUrl: nil,
                furniture: [],
                amenities: ["冷氣"],
                preferredHits: 0,
                preferredTotal: 0,
                preferredMatched: [],
                inferred: false,
                renovation: nil,
                nearPlaceName: nil,
                nearPlaceDistanceM: nil,
                nearPlaceApproximate: nil,
                delisted: false,
                updatedAt: nil,
                analysisStatus: nil,
                rank: nil
            )
        )
        .padding()
    }
}
