import { Route, Routes } from "react-router-dom";

import ProtectedLayout from "@/components/layouts/ProtectedLayout";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider } from "@/contexts/AuthContext";
import ForgotPassword from "@/pages/auth/ForgotPassword";
import Login from "@/pages/auth/Login";
import Register from "@/pages/auth/Register";
import ResendSetPasswordEmail from "@/pages/auth/ResendSetPasswordEmail";
import SetPassword from "@/pages/auth/SetPassword";
import Home from "@/pages/Home";
import MyTrips from "@/pages/MyTrips";
import NotFound from "@/pages/NotFound";
import TripDetail from "@/pages/TripDetail";
import TripManage from "@/pages/TripManage";

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route index element={<Home />} />
        <Route element={<ProtectedLayout />}>
          <Route path="/trips/my" element={<MyTrips />} />
          <Route path="/trips/:id/manage" element={<TripManage />} />
        </Route>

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
        <Route path="/trips/:id" element={<TripDetail />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      <Toaster />
    </AuthProvider>
  );
}
