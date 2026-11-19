import fs from "node:fs";
import path from "node:path";
import { initializeApp, getApps, getApp } from "firebase/app";
import { getFirestore, doc, setDoc } from "firebase/firestore";
import { SEED_BUILDINGS } from "../data/seed-buildings";

/**
 * Load environment variables from `.env.local` or `.env` when running via `npx tsx`.
 */
function loadLocalEnv(): void {
  const candidates = [".env.local", ".env"];
  for (const filename of candidates) {
    const filePath = path.resolve(process.cwd(), filename);
    if (!fs.existsSync(filePath)) continue;

    const content = fs.readFileSync(filePath, "utf8");
    for (const rawLine of content.split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line || line.startsWith("#")) continue;
      const eqIndex = line.indexOf("=");
      if (eqIndex === -1) continue;
      const key = line.slice(0, eqIndex).trim();
      const value = line
        .slice(eqIndex + 1)
        .trim()
        .replace(/^['"]|['"]$/g, "");
      if (!(key in process.env)) {
        process.env[key] = value;
      }
    }
  }
}

async function seedFirestore(): Promise<void> {
  loadLocalEnv();

  const firebaseConfig = {
    apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY,
    authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN,
    projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID,
    storageBucket: process.env.NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET,
    messagingSenderId: process.env.NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID,
    appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID,
    measurementId: process.env.NEXT_PUBLIC_FIREBASE_MEASUREMENT_ID,
  };

  if (!firebaseConfig.apiKey || !firebaseConfig.projectId) {
    throw new Error(
      "Missing NEXT_PUBLIC_FIREBASE_API_KEY or NEXT_PUBLIC_FIREBASE_PROJECT_ID in .env.local"
    );
  }

  const app = getApps().length > 0 ? getApp() : initializeApp(firebaseConfig);
  const db = getFirestore(app);

  const targetBuildings = SEED_BUILDINGS.filter((b) => !b.is_baseline);

  console.log(
    `Seeding ${targetBuildings.length} Westchester luxury buildings into Firestore project "${firebaseConfig.projectId}"...`
  );

  for (const building of targetBuildings) {
    const buildingRef = doc(db, "buildings", building.slug);
    await setDoc(
      buildingRef,
      {
        ...building,
        updated_at: new Date().toISOString(),
      },
      { merge: true }
    );
    console.log(`  ✓ Upserted buildings/${building.slug} (${building.name})`);
  }

  console.log("Firestore seeding completed successfully.");
  process.exit(0);
}

seedFirestore().catch((error) => {
  console.error("Failed to seed Firestore:", error);
  process.exit(1);
});

