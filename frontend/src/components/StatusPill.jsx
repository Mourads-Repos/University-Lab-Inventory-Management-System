import React from "react";

const COLOR_MAP = {
  Available: "bg-emerald-700 text-white",
  Approved: "bg-emerald-700 text-white",
  Active: "bg-emerald-700 text-white",
  Returned: "bg-emerald-700 text-white",
  Good: "bg-emerald-700 text-white",
  "On loan": "bg-teal-700 text-white",
  Completed: "bg-teal-700 text-white",
  Issued: "bg-teal-700 text-white",
  Loaned: "bg-amber-600 text-white",
  Pending: "bg-amber-600 text-white",
  "Pending approval": "bg-amber-600 text-white",
  "Due tomorrow": "bg-amber-600 text-white",
  "Returned late": "bg-amber-600 text-white",
  "Damaged unit": "bg-amber-600 text-white",
  Damaged: "bg-amber-600 text-white",
  "Under Maintenance": "bg-amber-700 text-white",
  Overdue: "bg-red-700 text-white",
  Rejected: "bg-red-700 text-white",
  Lost: "bg-red-700 text-white",
  Decommissioned: "bg-red-800 text-white",
  "Out of stock": "bg-red-700 text-white",
  "Low stock": "bg-steel text-white",
  New: "bg-steel text-white",
  Inactive: "bg-gray-500 text-white",
  Cancelled: "bg-gray-500 text-white",
  Expired: "bg-gray-500 text-white",
  Unavailable: "bg-gray-500 text-white",
};

export default function StatusPill({ status }) {
  const cls = COLOR_MAP[status] || "bg-gray-600 text-white";
  return (
    <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {status}
    </span>
  );
}
