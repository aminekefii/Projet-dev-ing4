from rest_framework.response import Response
from rest_framework.views import APIView

from contact.views import IsAdmin
from courses.views import IsStudent

from . import services


class StudentDashboardView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        return Response(services.student_dashboard(request.user))


class AdminDashboardView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response(services.admin_dashboard())


class AdminStatsView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response(services.admin_stats())
