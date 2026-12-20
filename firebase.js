// Import the functions you need from the SDKs you need
import { initializeApp } from "firebase/app";
import { getAnalytics } from "firebase/analytics";
// TODO: Add SDKs for Firebase products that you want to use
// https://firebase.google.com/docs/web/setup#available-libraries

// Your web app's Firebase configuration
// For Firebase JS SDK v7.20.0 and later, measurementId is optional
const firebaseConfig = {
  apiKey: "AIzaSyDcNUdjLSny-PEvIX8lXdSjquPxX80j0-s",
  authDomain: "visionaid-2e67b.firebaseapp.com",
  projectId: "visionaid-2e67b",
  storageBucket: "visionaid-2e67b.firebasestorage.app",
  messagingSenderId: "252239312829",
  appId: "1:252239312829:web:2b8240035002b2da4e44d4",
  measurementId: "G-P3BZS71S1M"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
const analytics = getAnalytics(app);
