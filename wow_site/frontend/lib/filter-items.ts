export const NECESSARY_AMENITY_KEYS = [
  "has_elevator",
  "has_parking",
  "has_air_conditioner",
  "has_refrigerator",
  "has_washing_machine",
  "has_water_heater",
  "cooking_allowed",
  "pet_allowed",
  "has_balcony",
  "has_bed",
  "has_cable",
  "has_internet",
] as const;

export const BASIC_PREFERENCE_AMENITY_KEYS = [
  "has_tv",
  "has_sofa",
  "has_gas",
  "has_wardrobe",
] as const;

export const BASIC_PREFERENCE_FURNITURE_KEYS = [
  "bathtub",
  "dry_wet_separation",
  "range_hood",
  "mirror",
  "microwave",
  "sink",
  "exhaust_fan",
  "window",
] as const;
