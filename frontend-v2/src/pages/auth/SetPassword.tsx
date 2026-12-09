import { ArrowLeft, Eye, EyeOff, Compass } from "lucide-react";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useParams } from "react-router";

import { Alert, AlertDescription } from "@/app/components/ui/alert";
import { Button } from "@/app/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/app/components/ui/card";
import { Input } from "@/app/components/ui/input";
import { Label } from "@/app/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { validator } from "@/lib/utils";

const COPY = {
  // Invite flow: an account created for someone added to a trip.
  set: {
    subtitle: "Set your password",
    title: "Create Password",
    description: "Choose a strong password for your account",
    submit: "Set Password",
    submitting: "Setting password...",
    expiredPath: "/resend-set-password-email",
  },
  // Forgot-password flow, linked from the reset email.
  reset: {
    subtitle: "Reset your password",
    title: "Choose a New Password",
    description: "Pick a new password. You'll be signed out everywhere else.",
    submit: "Reset Password",
    submitting: "Resetting password...",
    expiredPath: "/forgot-password",
  },
};

const EXPIRED_TOKEN_ERROR = "Invalid or expired token";

export default function SetPassword({
  mode = "set",
}: {
  mode?: "set" | "reset";
}) {
  const copy = COPY[mode];
  const navigate = useNavigate();
  const { userId, token } = useParams();
  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<any>();
  const { setPassword, error } = useAuth();
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  const onSubmit = async (data: any) => {
    try {
      setIsLoading(true);
      const success = await setPassword({
        user_id: userId,
        token,
        ...data,
      });
      if (success) {
        navigate(mode === "reset" ? "/login?reset=1" : "/login");
      }
    } finally {
      setIsLoading(false);
    }
  };

  // A dead link can't be retried: send them to request a fresh one. Reading
  // `error` here (not right after the await) sees the value setPassword set.
  useEffect(() => {
    if (error !== EXPIRED_TOKEN_ERROR) return;
    const timer = setTimeout(() => navigate(copy.expiredPath), 3000);
    return () => clearTimeout(timer);
  }, [error, copy.expiredPath, navigate]);

  return (
    <div
      className="min-h-screen bg-background flex items-center justify-center p-4"
      style={{ fontFamily: "'Plus Jakarta Sans', sans-serif" }}
    >
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <Link
            to="/"
            className="inline-flex items-center text-sm text-muted-foreground hover:text-foreground transition-colors mb-6"
          >
            <ArrowLeft className="w-4 h-4 mr-1" />
            Back to Browse
          </Link>
          <div className="flex items-center justify-center gap-2 mb-2">
            <Compass className="w-8 h-8 text-primary" />
            <h1 className="text-2xl font-bold">Jelajah</h1>
          </div>
          <p className="text-muted-foreground">{copy.subtitle}</p>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>{copy.title}</CardTitle>
            <CardDescription>{copy.description}</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              {error && (
                <Alert variant="destructive">
                  <AlertDescription>
                    {error === EXPIRED_TOKEN_ERROR
                      ? "This link is invalid or has expired. Taking you to request a new one..."
                      : error}
                  </AlertDescription>
                </Alert>
              )}

              <div className="space-y-2">
                <Label htmlFor="new_password">New Password</Label>
                <div className="relative">
                  <Input
                    id="new_password"
                    type={showPassword ? "text" : "password"}
                    placeholder="Enter your password"
                    className="pr-10"
                    aria-invalid={errors.new_password ? "true" : "false"}
                    {...register("new_password", {
                      required: validator.required,
                      pattern: validator.password,
                    })}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-1/2 transform -translate-y-1/2 text-muted-foreground hover:text-foreground"
                  >
                    {showPassword ? (
                      <EyeOff className="w-4 h-4" />
                    ) : (
                      <Eye className="w-4 h-4" />
                    )}
                  </button>
                </div>
                {errors.new_password && (
                  <p className="text-xs text-destructive">
                    {errors.new_password.message as string}
                  </p>
                )}
              </div>

              <div className="space-y-2">
                <Label htmlFor="new_password2">Confirm Password</Label>
                <div className="relative">
                  <Input
                    id="new_password2"
                    type={showConfirmPassword ? "text" : "password"}
                    placeholder="Confirm your password"
                    className="pr-10"
                    aria-invalid={errors.new_password2 ? "true" : "false"}
                    {...register("new_password2", {
                      required: "Please confirm your password",
                      validate: (value: string) =>
                        value === watch("new_password") ||
                        "Passwords do not match",
                    })}
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                    className="absolute right-3 top-1/2 transform -translate-y-1/2 text-muted-foreground hover:text-foreground"
                  >
                    {showConfirmPassword ? (
                      <EyeOff className="w-4 h-4" />
                    ) : (
                      <Eye className="w-4 h-4" />
                    )}
                  </button>
                </div>
                {errors.new_password2 && (
                  <p className="text-xs text-destructive">
                    {errors.new_password2.message as string}
                  </p>
                )}
              </div>

              <Button type="submit" className="w-full" disabled={isLoading}>
                {isLoading ? copy.submitting : copy.submit}
              </Button>
            </form>
          </CardContent>
        </Card>

        <div className="text-center">
          <p className="text-sm text-muted-foreground">
            Already have a password?{" "}
            <Link
              to="/login"
              className="text-primary hover:underline font-medium"
            >
              Sign in here
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
