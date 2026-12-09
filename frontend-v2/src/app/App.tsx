import {
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router";

import { Toaster } from "./components/ui/sonner";
import { DesktopAIBuilder } from "./components/DesktopAIBuilder";
import { DesktopBuddies } from "./components/DesktopBuddies";
import { DesktopExplore } from "./components/DesktopExplore";
import { DesktopPlanHome } from "./components/DesktopPlanHome";
import { DesktopTripDetail } from "./components/DesktopTripDetail";
import { DesktopTrips } from "./components/DesktopTrips";
import { Onboarding } from "./components/Onboarding";

import AppShell from "@/components/layouts/AppShell";
import ProtectedLayout from "@/components/layouts/ProtectedLayout";
import ForgotPassword from "@/pages/auth/ForgotPassword";
import Login from "@/pages/auth/Login";
import Messages from "@/pages/Messages";
import Profile from "@/pages/Profile";
import Register from "@/pages/auth/Register";
import ResendSetPasswordEmail from "@/pages/auth/ResendSetPasswordEmail";
import SetPassword from "@/pages/auth/SetPassword";
import NotFound from "@/pages/NotFound";
import { AuthProvider } from "@/contexts/AuthContext";
import { MessagesProvider } from "@/contexts/MessagesContext";
import { TripsProvider } from "@/contexts/TripsContext";
import { TripProvider } from "@/contexts/TripContext";
import { MembersProvider } from "@/contexts/MembersContext";
import { ItinerariesProvider } from "@/contexts/ItinerariesContext";
import { ExpensesProvider } from "@/contexts/ExpensesContext";
import { ChecklistProvider } from "@/contexts/ChecklistContext";
import { PackingItemsProvider } from "@/contexts/PackingItemsContext";
import { TagsProvider } from "@/contexts/TagsContext";

function PlanHomePage() {
  const navigate = useNavigate();
  return (
    <DesktopPlanHome
      onPlanIt={(q: string) => navigate("/ai-builder", { state: { query: q } })}
    />
  );
}

function AIBuilderPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  // Plan home passes the prompt as router state; ?q= survives a login redirect.
  // Empty means the builder asks where they want to go.
  const query: string =
    (location.state as any)?.query || searchParams.get("q") || "";
  return (
    <DesktopAIBuilder
      initialQuery={query}
      onSave={(trip) => navigate(`/trips/${trip.id}`)}
    />
  );
}

function TripDetailPage() {
  const navigate = useNavigate();
  const { id } = useParams();
  return (
    <TripProvider>
      <MembersProvider>
        <ItinerariesProvider>
          <ExpensesProvider>
            <ChecklistProvider>
              <PackingItemsProvider>
                <DesktopTripDetail
                  tripId={id as string}
                  onBack={() => navigate("/trips")}
                />
              </PackingItemsProvider>
            </ChecklistProvider>
          </ExpensesProvider>
        </ItinerariesProvider>
      </MembersProvider>
    </TripProvider>
  );
}

function OnboardingPage() {
  const navigate = useNavigate();
  return <Onboarding onFinish={() => navigate("/")} />;
}

export default function App() {
  return (
    <AuthProvider>
      {/* Unread DM count for the nav badge; polls only while signed in. */}
      <MessagesProvider>
        <Routes>
          {/* Auth & full-screen routes (no app shell) */}
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/set-password/:userId/:token" element={<SetPassword />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route
            path="/reset-password/:userId/:token"
            element={<SetPassword mode="reset" />}
          />
          <Route
            path="/resend-set-password-email"
            element={<ResendSetPasswordEmail />}
          />
          <Route path="/onboarding" element={<OnboardingPage />} />

          {/* App shell routes */}
          <Route
            element={
              // TagsProvider sits here because the trip form (reachable from the
              // home, trips, and trip-detail screens) picks tags from it.
              <TripsProvider>
                <TagsProvider>
                  <AppShell />
                </TagsProvider>
              </TripsProvider>
            }
          >
            <Route index element={<PlanHomePage />} />
            <Route path="/explore" element={<DesktopExplore />} />
            <Route path="/ai-builder" element={<AIBuilderPage />} />
            <Route path="/trips/:id" element={<TripDetailPage />} />

            <Route element={<ProtectedLayout />}>
              <Route path="/trips" element={<DesktopTrips />} />
              <Route path="/buddies" element={<DesktopBuddies />} />
              <Route path="/messages" element={<Messages />} />
              <Route path="/profile" element={<Profile />} />
            </Route>
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes>
      </MessagesProvider>
      <Toaster />
    </AuthProvider>
  );
}
