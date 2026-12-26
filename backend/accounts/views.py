"""
accounts/views.py
--------------------
POST /api/auth/login/   — returns {access, refresh, user}
POST /api/auth/logout/  — blacklists the refresh token
GET  /api/auth/me/      — current user's profile
/api/users/             — admin-only user management (Section 1: "Admin can manage users")
"""
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from accounts.models import User, AuditLog
from accounts.permissions import IsAdmin
from accounts.serializers import UserSerializer, UserCreateSerializer


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            username = request.data.get("username", "")
            user = User.objects.filter(username=username).first()
            AuditLog.objects.create(
                actor=user, action=AuditLog.Action.LOGIN,
                target_model="User", target_id=str(user.id) if user else "",
                ip_address=getattr(request, "_audit_ip", None),
            )
        return response


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response({"detail": "refresh token required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            RefreshToken(refresh_token).blacklist()
        except TokenError:
            return Response({"detail": "invalid or already blacklisted token"}, status=status.HTTP_400_BAD_REQUEST)

        AuditLog.objects.create(
            actor=request.user, action=AuditLog.Action.LOGOUT,
            target_model="User", target_id=str(request.user.id),
            ip_address=getattr(request, "_audit_ip", None),
        )
        return Response(status=status.HTTP_205_RESET_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("username")
    permission_classes = [IsAdmin]

    def get_serializer_class(self):
        return UserCreateSerializer if self.action == "create" else UserSerializer
