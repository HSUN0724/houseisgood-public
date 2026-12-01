import Image from "next/image";

export type GalleryImage = {
  position: number;
  url: string;
  alt: string;
};

function ZoomBadge() {
  return (
    <span
      aria-hidden="true"
      className="absolute right-2 top-2 flex h-7 w-7 items-center justify-center rounded-full bg-slate-950/55 text-white opacity-0 backdrop-blur transition group-hover:opacity-100 group-focus-visible:opacity-100"
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.8}
        className="h-4 w-4"
      >
        <path
          d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </span>
  );
}

const photoButtonClass =
  "group relative block w-full cursor-zoom-in overflow-hidden rounded-xl border border-slate-200 bg-slate-100 text-left disabled:cursor-default dark:border-night-border dark:bg-white/5";

export function ListingGallery({
  images,
  onOpen,
}: {
  images: GalleryImage[];
  onOpen: (index: number) => void;
}) {
  if (images.length === 0) return null;

  const main = images[0];
  const thumbs = images.slice(1, 5);
  const hidden = Math.max(0, images.length - 5);

  return (
    <section
      id="photos"
      aria-labelledby="photos-heading"
      className="card scroll-mt-24 p-3 sm:p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-3 pt-1">
        <h2 id="photos-heading" className="section-title">
          房屋照片
        </h2>
        <div className="flex items-center gap-3">
          <span className="text-sm text-slate-500 dark:text-slate-400">
            共 {images.length} 張
          </span>
          {hidden > 0 && (
            <button
              type="button"
              className="text-sm font-medium text-emerald-700 underline-offset-4 hover:underline dark:text-emerald-400"
              onClick={() => onOpen(5)}
            >
              查看全部
            </button>
          )}
        </div>
      </div>

      {images.length === 1 && (
        <button
          type="button"
          className={`${photoButtonClass} aspect-[16/10] sm:aspect-[21/9]`}
          aria-label="放大預覽：第 1 張照片"
          onClick={() => onOpen(0)}
        >
          <Image
            src={main.url}
            alt={main.alt}
            fill
            sizes="100vw"
            loading="eager"
            decoding="async"
            className="object-cover transition duration-300 group-hover:scale-[1.02]"
          />
          <ZoomBadge />
        </button>
      )}

      {images.length === 2 && (
        <div className="grid grid-cols-2 gap-2">
          {images.map((image, index) => (
            <button
              key={image.position}
              type="button"
              className={`${photoButtonClass} aspect-[4/3]`}
              aria-label={`放大預覽：第 ${index + 1} 張照片`}
              onClick={() => onOpen(index)}
            >
              <Image
                src={image.url}
                alt={image.alt}
                fill
                sizes="50vw"
                loading={index === 0 ? "eager" : "lazy"}
                decoding="async"
                className="object-cover transition duration-300 group-hover:scale-[1.02]"
              />
              <ZoomBadge />
            </button>
          ))}
        </div>
      )}

      {images.length >= 3 && (
        <div className="detail-photo-grid grid gap-2 md:aspect-[11/3] md:grid-rows-[minmax(0,1fr)] md:grid-cols-[minmax(0,1.8fr)_minmax(0,1fr)]">
          <button
            type="button"
            className={`${photoButtonClass} aspect-[16/10] min-h-0 md:aspect-auto md:h-full`}
            aria-label="放大預覽：第 1 張照片"
            onClick={() => onOpen(0)}
          >
            <Image
              src={main.url}
              alt={main.alt}
              fill
              sizes="(min-width: 768px) 60vw, 100vw"
              loading="eager"
              decoding="async"
              className="object-cover transition duration-300 group-hover:scale-[1.02]"
            />
            <ZoomBadge />
          </button>

          <div
            className={`grid min-h-0 gap-2 ${
              thumbs.length === 2
                ? "grid-cols-2 md:grid-cols-1 md:grid-rows-2"
                : thumbs.length === 3
                  ? "grid-cols-3 md:grid-cols-2 md:grid-rows-2"
                  : "grid-cols-4 md:grid-cols-2 md:grid-rows-2"
            } md:h-full md:grid-rows-[repeat(2,minmax(0,1fr))]`}
          >
            {thumbs.map((image, index) => {
              const galleryIndex = index + 1;
              const showMore = hidden > 0 && index === thumbs.length - 1;
              return (
                <button
                  key={image.position}
                  type="button"
                  className={`${photoButtonClass} aspect-square min-h-0 md:aspect-auto md:h-full ${
                    thumbs.length === 3 && index === 0 ? "md:col-span-2" : ""
                  }`}
                  aria-label={
                    showMore
                      ? `放大預覽：第 ${galleryIndex + 1} 張照片，還有 ${hidden} 張`
                      : `放大預覽：第 ${galleryIndex + 1} 張照片`
                  }
                  onClick={() => onOpen(galleryIndex)}
                >
                  <Image
                    src={image.url}
                    alt={image.alt}
                    fill
                    sizes="25vw"
                    loading="lazy"
                    decoding="async"
                    className="object-cover transition duration-300 group-hover:scale-[1.02]"
                  />
                  {showMore && (
                    <span
                      aria-hidden="true"
                      className="absolute inset-0 flex items-center justify-center bg-slate-950/60 text-lg font-semibold text-white backdrop-blur-sm"
                    >
                      +{hidden}
                    </span>
                  )}
                  <ZoomBadge />
                </button>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
